"""
Break-It-On-Purpose Experiment (Day 7 Lab)

Objective:
Move `save_order` ABOVE `interrupt()` in the approval node, approve once,
and count the rows in the file. Explain why this happens, and confirm why
saving must strictly occur in the operations node AFTER approval.
"""

import os
import csv
import uuid
from langgraph.graph import StateGraph, START, END
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import interrupt, Command
from tools import save_order
from graph import StoreState, sales, after_approval, decline

BREAK_CSV = "data/break_test_orders.csv"

def count_rows(path: str = BREAK_CSV) -> int:
    if not os.path.exists(path):
        return 0
    with open(path, "r", encoding="utf-8") as f:
        rows = list(csv.reader(f))
        return max(0, len(rows) - 1) if rows else 0

def buggy_owner_approval(state: StoreState) -> dict:
    """
    INTENTIONALLY BUGGY NODE:
    save_order() is executed BEFORE interrupt()!
    """
    o = state["order"]

    # BUG: side effect executed before approval!
    print("   [!] Executing save_order() inside buggy_owner_approval...")
    save_order(o, path=BREAK_CSV)

    # Pause graph and request human authorization
    decision = interrupt({
        "question": "Approve this stationery order?",
        "order": o,
    })

    return {"approved": str(decision).strip().lower() in ("yes", "y")}

def buggy_operations(state: StoreState) -> dict:
    o = state["order"]
    return {
        "reply": f"Confirmed, {o['name']}! {o['qty']} x {o['item']} ready for pickup on {o['date']}."
    }

def run_break_experiment():
    print("=" * 70)
    print(" EXPERIMENT: Break It On Purpose (Moving save_order above interrupt)")
    print("=" * 70)

    # 1. Clean up old test file
    if os.path.exists(BREAK_CSV):
        os.remove(BREAK_CSV)

    # 2. Build the intentionally flawed graph
    builder = StateGraph(StoreState)
    builder.add_node("sales", sales)
    builder.add_node("buggy_owner_approval", buggy_owner_approval)
    builder.add_node("buggy_operations", buggy_operations)
    builder.add_node("decline", decline)

    builder.add_edge(START, "sales")
    builder.add_edge("sales", "buggy_owner_approval")
    builder.add_conditional_edges(
        "buggy_owner_approval",
        after_approval,
        {"operations": "buggy_operations", "decline": "decline"},
    )
    builder.add_edge("buggy_operations", END)
    builder.add_edge("decline", END)

    buggy_graph = builder.compile(checkpointer=InMemorySaver())

    # 3. Step 1: Initial invocation (up to interrupt)
    config = {"configurable": {"thread_id": f"break-test-{uuid.uuid4()}"}}
    msg = "I am Ravi, 10 pen packs for tomorrow"

    print("\n--- Step 1: Invoking graph until interrupt() ---")
    res1 = buggy_graph.invoke({"message": msg}, config)

    rows_at_pause = count_rows()
    print(f"-> Graph reached interrupt: {'__interrupt__' in res1}")
    print(f"-> Row count in file BEFORE owner even approved: {rows_at_pause} row(s)")
    assert rows_at_pause == 1, "save_order executed prematurely before owner answered!"

    # 4. Step 2: Resume with 'yes'
    print("\n--- Step 2: Resuming graph with Command(resume='yes') ---")
    res2 = buggy_graph.invoke(Command(resume="yes"), config)
    rows_after_resume = count_rows()

    print(f"-> Graph completed with reply: {res2['reply']}")
    print(f"-> Row count in file AFTER resuming and approving once: {rows_after_resume} row(s)")
    assert rows_after_resume == 2, "Row was duplicated due to node replay on resume!"

    # 5. Root Cause Explanation
    print("\n" + "=" * 70)
    print(" EXPLANATION OF WHAT HAPPENED:")
    print("=" * 70)
    print("1. PREMATURE WRITE:")
    print("   When graph.invoke() ran, buggy_owner_approval executed save_order() BEFORE")
    print("   interrupt(). The order was saved to disk before the owner even said yes!")
    print("   If the owner later rejected ('no'), that unapproved order would permanently")
    print("   remain in the store records.")
    print()
    print("2. DUPLICATE WRITE ON RESUME:")
    print("   When graph.invoke(Command(resume='yes')) is called, LangGraph loads the checkpoint")
    print("   and RE-EXECUTES the paused node from its first line!")
    print("   Because save_order() was placed before interrupt(), it ran a SECOND time during")
    print("   node replay, creating a duplicate row for a single student order.")
    print()
    print("3. ARCHITECTURAL FIX:")
    print("   Keep nodes idempotent before interrupt(). Never execute irreversible side-effects")
    print("   (database writes, billing, sending emails) before or inside an interrupt node.")
    print("   All persistence must happen in a downstream node (operations) reached ONLY")
    print("   via an edge conditioned on state['approved'] == True.")
    print("=" * 70 + "\n")

if __name__ == "__main__":
    run_break_experiment()
