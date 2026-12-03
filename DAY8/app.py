"""
app.py – BrightPage Stationery & Office Supplies AI Workforce CLI.

Run from DAY8/:
    python app.py
"""
import logging
import uuid
from langgraph.types import Command
from langgraph.errors import GraphRecursionError

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(message)s",
    handlers=[logging.FileHandler("team.log", encoding="utf-8"), logging.StreamHandler()],
)

from team import graph


def run():
    print("BrightPage Stationery & Office Supplies – AI Workforce")
    print("Type a customer message, or start with 'Owner:' for marketing requests. 'quit' to stop.\n")

    while True:
        msg = input("\n> ").strip()
        if msg.lower() in ("quit", "exit", "q"):
            print("Goodbye!")
            break

        config = {
            "configurable": {"thread_id": str(uuid.uuid4())},
            "recursion_limit": 15,
        }
        try:
            result = graph.invoke({"message": msg, "done": []}, config)
            if "__interrupt__" in result:
                o = result["__interrupt__"][0].value["order"]
                print(
                    f"\nOWNER, approve? {o['customer_name']} · {o['qty']} × {o['item']} · "
                    f"{o['delivery_type']} · {o['delivery_date']} · Rs {o['total']:.0f}"
                )
                answer = input("yes / no: ").strip()
                result = graph.invoke(Command(resume=answer), config)
            print("Bot:", result["reply"])
        except GraphRecursionError:
            print("Bot: Sorry, that took longer than expected. The store owner will reply personally.")
        except Exception:
            logging.getLogger("team").exception("error")
            print("Bot: Sorry, something went wrong. Please try again.")


if __name__ == "__main__":
    run()
