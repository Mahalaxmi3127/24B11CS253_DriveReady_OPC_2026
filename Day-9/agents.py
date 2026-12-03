import logging, os
from typing import Literal, Optional
from pydantic import BaseModel, Field
from langchain.agents import create_agent
from langgraph.types import interrupt
from tools import llm, ITEMS, get_price, is_open, search_faq, save_order, send_email

log = logging.getLogger("team")

class Order(BaseModel):
    name: str = Field(description="Student's first name")
    item: Literal["notebook", "pen pack", "a4 paper ream", "geometry box", "scientific calculator"] = Field(description="Catalog item")
    qty: int = Field(description="How many", ge=1)
    date: str = Field(description="Pickup date as the student said it")
    urgent: bool = Field(description="True if the student needs urgent same-day pickup")

class OrderCheck(BaseModel):
    complete: bool = Field(description="True only if name, item, quantity and pickup date are ALL given")
    order: Optional[Order] = Field(default=None, description="Fill only when complete is true")

SALES_PROMPT = """You are Sales & Support for the Campus Stationery Store.
Use get_price, is_open and search_faq; never guess. If the student wants to order,
make sure you have name, item, quantity, pickup date and urgent; ask for anything missing.
When an order is complete, tell them the total and that the owner will confirm it. Under 60 words."""

CHECK_PROMPT = ("Extract the order from the student's message. Always call the tool. "
                "If name, item, quantity or pickup date is missing, set complete=false and leave order empty.")

sales_agent = create_agent(model=llm, tools=[get_price, is_open, search_faq], system_prompt=SALES_PROMPT)
checker = llm.with_structured_output(OrderCheck)

def sales(state: dict) -> dict:
    result = sales_agent.invoke({"messages": [{"role": "user", "content": state["message"]}]})
    update = {"reply": result["messages"][-1].content, "done": state.get("done", []) + ["sales"]}
    check = None
    for _ in range(2):                           # one retry: the model sometimes skips the tool call
        try:
            check = checker.invoke([("system", CHECK_PROMPT), ("human", state["message"])])
            break
        except Exception:
            log.warning("sales: order check failed, retrying")
    if check and check.complete and check.order:
        o = check.order.model_dump()
        o["total"] = ITEMS[o["item"]] * o["qty"]
        update["order"] = o
    log.info("sales: order=%s", update.get("order"))
    return update

def marketing(state: dict) -> dict:
    post = llm.invoke([
        ("system", "You write short, friendly Instagram posts for the Campus Stationery Store. "
                   "Under 40 words. Never invent prices or offers the owner didn't give."),
        ("human", state["message"])]).content
    log.info("marketing: draft post written")
    return {"post": post, "reply": "Draft post for you to review:\n" + post,
            "done": state.get("done", []) + ["marketing"]}

def owner_approval(state: dict) -> dict:
    decision = interrupt({"question": "Approve this order?", "order": state["order"]})
    approved = str(decision).strip().lower() in ("yes", "y")
    log.info("owner_approval: approved=%s", approved)
    return {"approved": approved}

def operations(state: dict) -> dict:
    o = state["order"]
    save_order(o)
    invoice = (f"INVOICE · Campus Stationery Store\n{o['name']} · {o['qty']} x {o['item']}"
               f"{' (urgent pickup)' if o['urgent'] else ''} · pickup {o['date']}\nTotal: Rs {o['total']}")
    send_email(os.environ["OWNER_EMAIL"], f"Invoice: {o['name']} · Rs {o['total']}", invoice)   # new
    log.info("operations: saved and invoiced Rs %s", o["total"])
    return {"invoice": invoice, "reply": f"Confirmed, {o['name']}!\n{invoice}",
            "done": state.get("done", []) + ["operations"]}

def decline(state: dict) -> dict:
    log.info("decline: owner said no")
    return {"reply": "Sorry, we can't confirm this order right now. The store owner will contact you shortly."}
