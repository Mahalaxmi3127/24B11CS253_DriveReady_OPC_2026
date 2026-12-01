import uuid
from langgraph.types import Command
from graph import graph

def run_app():
    print("=" * 65)
    print("  Campus Stationery Store AI Assistant - Student & Owner Approval CLI")
    print("=" * 65)
    print("Type your order (e.g. 'I am Ravi, 5 notebooks for tomorrow').")
    print("Items: notebook, pen pack, A4 paper ream, geometry box, scientific calculator")
    print("Type 'quit' or 'exit' to stop.\n")

    while True:
        try:
            msg = input("\nStudent (or 'quit'): ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nExiting session.")
            break

        if not msg:
            continue
        if msg.lower() in ("quit", "exit"):
            print("Session ended.")
            break

        # A distinct thread_id per order conversation
        thread_id = str(uuid.uuid4())
        config = {"configurable": {"thread_id": thread_id}}

        try:
            result = graph.invoke({"message": msg}, config)

            # Execution paused at the human-in-the-loop approval node
            if "__interrupt__" in result:
                order = result["__interrupt__"][0].value["order"]

                print("\n" + "-" * 50)
                print(" [STORE OWNER APPROVAL REQUEST]")
                print(f" Student : {order.get('name')}")
                print(f" Item    : {order.get('qty')} x {order.get('item')}")
                print(f" Pickup  : {order.get('date')}")
                print(f" Urgent  : {order.get('urgent')}")
                print(f" Total   : Rs {order.get('total')}")
                print("-" * 50)

                answer = input("OWNER: Approve this order? (yes / no): ").strip()
                result = graph.invoke(Command(resume=answer), config)

            print("\nBot:", result.get("reply", "No reply generated."))

        except Exception as e:
            print("\nBot: Sorry, I couldn't process that order. Please mention your name, an item from our catalog, quantity, and pickup date.")
            print(f"     (Validation note: {e})")

if __name__ == "__main__":
    run_app()
