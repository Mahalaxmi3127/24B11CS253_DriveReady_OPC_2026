import os
import csv
import uuid
from langgraph.types import Command
from pydantic import ValidationError
from graph import graph, StationeryOrder

TEST_CSV = "data/orders.csv"

def count_csv_rows(path: str = TEST_CSV) -> int:
    """Return number of data rows in the target CSV file (excluding header)."""
    if not os.path.exists(path):
        return 0
    with open(path, "r", encoding="utf-8") as f:
        rows = list(csv.reader(f))
        return max(0, len(rows) - 1) if rows else 0

def test_yes_approval_path():
    """YES flow: graph pauses, owner approves, operations saves exactly one row."""
    initial_rows = count_csv_rows()
    config = {"configurable": {"thread_id": f"test-yes-{uuid.uuid4()}"}}

    result = graph.invoke({"message": "I am Ravi, 5 notebooks for tomorrow"}, config)

    # 1. Graph paused at the human interrupt
    assert "__interrupt__" in result, "Graph must pause at owner_approval with __interrupt__"
    order = result["__interrupt__"][0].value["order"]
    assert order["name"] == "Ravi"
    assert order["item"] == "notebook"
    assert order["qty"] == 5
    assert order["total"] == 300

    # 2. Resume with "yes"
    resumed = graph.invoke(Command(resume="yes"), config)

    # 3. Reply is correct and CSV grew by exactly 1 row
    assert "Confirmed, Ravi!" in resumed["reply"]
    assert "Total: Rs 300" in resumed["reply"]
    final_rows = count_csv_rows()
    assert final_rows == initial_rows + 1, f"Expected 1 new row, got {final_rows - initial_rows}"
    print(" [PASS] test_yes_approval_path succeeded!")

def test_no_decline_path():
    """NO flow: graph pauses, owner declines, nothing is written."""
    initial_rows = count_csv_rows()
    config = {"configurable": {"thread_id": f"test-no-{uuid.uuid4()}"}}

    result = graph.invoke({"message": "I am Priya, 1 scientific calculator for Friday"}, config)

    assert "__interrupt__" in result, "Graph must pause at owner_approval"
    order = result["__interrupt__"][0].value["order"]
    assert order["name"] == "Priya"
    assert order["item"] == "scientific calculator"
    assert order["total"] == 750

    resumed = graph.invoke(Command(resume="no"), config)

    assert "cannot confirm this order" in resumed["reply"]
    final_rows = count_csv_rows()
    assert final_rows == initial_rows, f"No rows should be added on decline ({initial_rows} -> {final_rows})"
    print(" [PASS] test_no_decline_path succeeded!")

def test_pydantic_invalid_item_rejected():
    """Items outside the catalog fail Pydantic validation before the owner is asked."""
    try:
        StationeryOrder(name="Alice", item="gaming laptop", qty=1, date="tomorrow")
        assert False, "Pydantic should have raised ValidationError for an item outside the catalog"
    except ValidationError:
        print(" [PASS] test_pydantic_invalid_item_rejected succeeded!")

def test_invalid_quantity_rejected():
    """Zero or negative quantities are rejected by the schema."""
    try:
        StationeryOrder(name="Alice", item="notebook", qty=0, date="tomorrow")
        assert False, "Pydantic should have raised ValidationError for qty=0"
    except ValidationError:
        print(" [PASS] test_invalid_quantity_rejected succeeded!")

if __name__ == "__main__":
    print("\n--- Running Campus Stationery Approval Graph Automated Tests ---")
    test_pydantic_invalid_item_rejected()
    test_invalid_quantity_rejected()
    test_yes_approval_path()
    test_no_decline_path()
    print("\nAll automated tests passed successfully!\n")
