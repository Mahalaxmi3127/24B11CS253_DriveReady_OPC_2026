import csv
import os
import re
from dotenv import load_dotenv

# Load secret environment variables from .env
load_dotenv()

# Stationery catalog and pricing in rupees (per unit)
ITEMS = {
    "notebook": 60,
    "pen pack": 50,
    "a4 paper ream": 350,
    "geometry box": 180,
    "scientific calculator": 750,
}

# Words a student might use for each catalog item (used by the offline fallback)
ALIASES = {
    "notebook": r"\bnote\s?books?\b|\bcopy\b|\bcopies\b|\blong books?\b",
    "pen pack": r"\bpen\s?packs?\b|\bpens?\b|\bball\s?pens?\b",
    "a4 paper ream": r"\ba4\b|\breams?\b|\bpaper\b",
    "geometry box": r"\bgeometry\b|\bgeometry\s?box(?:es)?\b|\bcompass\b",
    "scientific calculator": r"\bcalculators?\b|\bscientific\b",
}

ORDER_FIELDS = ["name", "item", "qty", "date", "urgent", "total"]


def save_order(order: dict, path: str = "data/orders.csv") -> None:
    """Append one owner-approved stationery order to the records file."""
    folder = os.path.dirname(path)
    os.makedirs(folder if folder else ".", exist_ok=True)
    is_new = not os.path.exists(path) or os.path.getsize(path) == 0

    record = {
        "name": order.get("name", ""),
        "item": order.get("item", ""),
        "qty": order.get("qty", 1),
        "date": order.get("date", ""),
        "urgent": order.get("urgent", False),
        "total": order.get("total", 0),
    }

    with open(path, "a", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=ORDER_FIELDS)
        if is_new:
            writer.writeheader()
        writer.writerow(record)


class FallbackStructuredExtractor:
    """Offline extractor used when the Groq API key is a placeholder or missing."""

    def __init__(self, schema):
        self.schema = schema

    def invoke(self, message: str):
        msg = message.lower()

        # Detect item first, so "A4" in "A4 paper" is never mistaken for a quantity
        item = "unknown"
        for canonical in ITEMS:
            if canonical in msg:
                item = canonical
                break
        if item == "unknown":
            for canonical, pattern in ALIASES.items():
                if re.search(pattern, msg):
                    item = canonical
                    break

        # Extract quantity (ignore the "4" in "a4")
        qty_source = re.sub(r"\ba4\b", " ", msg)
        qty_match = re.search(r"(\d+)", qty_source)
        qty = int(qty_match.group(1)) if qty_match else 1

        # Detect name
        name = "Student"
        name_match = re.search(r"(?:i am|i'm|name is|this is)\s+([a-zA-Z]+)", message, re.IGNORECASE)
        if name_match:
            name = name_match.group(1).capitalize()
        else:
            first_word = message.strip().split()[0].rstrip(",.!")
            if first_word.isalpha() and first_word.lower() not in (
                "hi", "hello", "hey", "need", "i", "order", "get", "want", "please"
            ):
                name = first_word.capitalize()

        # Detect pickup date
        date_match = re.search(
            r"(?:for|on|by)\s+([0-9]{1,2}(?:st|nd|rd|th)?\s+[a-zA-Z]+|[a-zA-Z]+\s+[0-9]{1,2}"
            r"|tomorrow|today|monday|tuesday|wednesday|thursday|friday|saturday|sunday)",
            msg,
            re.IGNORECASE,
        )
        date = date_match.group(1) if date_match else "Tomorrow"

        # Detect urgent same-day pickup (e.g. exam morning)
        urgent = any(w in msg for w in ("urgent", "urgently", "asap", "same-day", "same day", "immediately"))

        return self.schema(name=name, item=item, qty=qty, date=date, urgent=urgent)


# Initialize ChatGroq LLM (only if a real key is configured)
groq_api_key = os.getenv("GROQ_API_KEY", "")
is_real_key = bool(groq_api_key and not groq_api_key.startswith("gsk_your_groq"))

if is_real_key:
    try:
        from langchain_groq import ChatGroq

        llm = ChatGroq(model="openai/gpt-oss-20b", temperature=0.2, max_retries=3)
    except Exception:
        llm = None
else:
    llm = None
