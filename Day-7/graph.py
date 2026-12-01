from typing import Literal
from typing_extensions import TypedDict
from pydantic import BaseModel, Field
from langgraph.graph import StateGraph, START, END
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import interrupt
from tools import llm, ITEMS, save_order, FallbackStructuredExtractor

# -------------------------------------------------------------
# 1. Pydantic Hand-off Schema
# -------------------------------------------------------------
class StationeryOrder(BaseModel):
    """A stationery order taken from a student's message."""
    name: str = Field(description="Student's first name")
    item: Literal[
        "notebook", "pen pack", "a4 paper ream", "geometry box", "scientific calculator"
    ] = Field(description="Stationery item from our store catalog")
    qty: int = Field(description="Number of units wanted", ge=1, le=500)
    date: str = Field(description="Pickup date as stated by the student")
    urgent: bool = Field(default=False, description="True if the student needs same-day urgent pickup")

# -------------------------------------------------------------
# 2. Graph State
# -------------------------------------------------------------
class StoreState(TypedDict, total=False):
    message: str     # Student's raw chat message
    order: dict      # Clean structured draft prepared by the Sales Assistant
    approved: bool   # Decision recorded by the Store Owner Approval node
    reply: str       # Final message back to the student

# -------------------------------------------------------------
# 3. Structured Extractor Configuration
# -------------------------------------------------------------
if llm is not None:
    extractor = llm.with_structured_output(StationeryOrder)
else:
    extractor = FallbackStructuredExtractor(StationeryOrder)

# -------------------------------------------------------------
# 4. Graph Nodes
# -------------------------------------------------------------
def sales(state: StoreState) -> dict:
    """Sales Assistant Node: talks to the student and prepares a draft order."""
    order_obj = extractor.invoke(state["message"])
    order = order_obj.model_dump()

    # Price comes from the verified catalog, never from the LLM
    order["total"] = ITEMS.get(order["item"], 0) * order["qty"]
    return {"order": order}

def owner_approval(state: StoreState) -> dict:
    """Owner Approval Node: pauses execution and asks the store owner to authorize."""
    decision = interrupt({
        "question": "Approve this stationery order?",
        "order": state["order"],
    })
    is_approved = str(decision).strip().lower() in ("yes", "y", "approve", "approved", "true")
    return {"approved": is_approved}

def operations(state: StoreState) -> dict:
    """Store Operations Node: records the approved order and confirms it."""
    o = state["order"]
    save_order(o)
    return {
        "reply": f"Confirmed, {o['name']}! {o['qty']} x {o['item']} will be ready for pickup on {o['date']}. Total: Rs {o['total']}."
    }

def decline(state: StoreState) -> dict:
    """Decline Node: polite rejection when the owner does not approve."""
    name = state.get("order", {}).get("name", "Student")
    return {
        "reply": f"Sorry {name}, we cannot confirm this order right now. The store manager will contact you shortly."
    }

# -------------------------------------------------------------
# 5. Conditional Routing Logic
# -------------------------------------------------------------
def after_approval(state: StoreState) -> str:
    """Route to operations on approval; route to decline on rejection."""
    return "operations" if state.get("approved", False) else "decline"

# -------------------------------------------------------------
# 6. Graph Assembly & Compilation
# -------------------------------------------------------------
builder = StateGraph(StoreState)

builder.add_node("sales", sales)
builder.add_node("owner_approval", owner_approval)
builder.add_node("operations", operations)
builder.add_node("decline", decline)

builder.add_edge(START, "sales")
builder.add_edge("sales", "owner_approval")
builder.add_conditional_edges(
    "owner_approval",
    after_approval,
    {"operations": "operations", "decline": "decline"},
)
builder.add_edge("operations", END)
builder.add_edge("decline", END)

# Compile with InMemorySaver so state survives the interrupt
graph = builder.compile(checkpointer=InMemorySaver())
