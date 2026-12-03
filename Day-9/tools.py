import csv, os
from dotenv import load_dotenv
from langchain_groq import ChatGroq

load_dotenv()                                   # reads GROQ_API_KEY from .env
llm = ChatGroq(model="openai/gpt-oss-120b", temperature=0.2, max_retries=3)

ITEMS = {"notebook": 60, "pen pack": 50, "a4 paper ream": 350,
         "geometry box": 180, "scientific calculator": 750}

def save_order_csv(order: dict, path: str = "data/orders.csv") -> None:
    """Append one approved order to the orders file (the backup copy)."""
    os.makedirs("data", exist_ok=True)
    is_new = not os.path.exists(path)
    with open(path, "a", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=["name", "item", "qty", "date", "urgent", "total"])
        if is_new:
            writer.writeheader()
        writer.writerow(order)


import chromadb
from langchain.tools import tool

HOURS = {"monday": "9 am to 6 pm", "tuesday": "9 am to 6 pm", "wednesday": "9 am to 6 pm",
         "thursday": "9 am to 6 pm", "friday": "9 am to 6 pm", "saturday": "10 am to 2 pm",
         "sunday": "10 am to 2 pm"}

FAQS = {
    "delivery":        "We deliver within the campus (hostels, departments and library). Delivery is Rs 20, free for orders above Rs 500.",
    "payment":         "We accept UPI and cash. Orders above Rs 1,000 need a 50% advance by UPI.",
    "cancellation":    "Cancellation is free up to 2 hours before pickup. After that, the advance is not refunded.",
    "custom_printing": "Custom printing, spiral binding and lab-record covers need 48 hours' notice.",
    "notice":          "Regular orders need 4 hours' notice during opening hours.",
    "urgent":          "Urgent same-day pickup is available during opening hours, subject to stock.",
    "returns":         "Unused, unopened items can be exchanged within 7 days with the bill. Opened notebooks and pen packs cannot be returned.",
    "warranty":        "Scientific calculators carry a 1-year manufacturer warranty. Bring the bill for any claim.",
    "stock":           "Calculators, geometry boxes and A4 paper can run out quickly in exam season, so please order early.",
    "bills":           "A bill is provided with every order. Department and club purchases can get a GST bill on request.",
    "discounts":       "Bulk-order and department discounts need the owner's approval.",
    "pickup":          "Pickup is during opening hours: Monday to Friday 9 am to 6 pm, Saturday and Sunday 10 am to 2 pm.",
}

client = chromadb.PersistentClient(path="data/chroma")        # saved on disk
faq = client.get_or_create_collection(name="campus_stationery_faq")
faq.upsert(ids=list(FAQS.keys()), documents=list(FAQS.values()))

@tool
def get_price(item: str, qty: int = 1) -> str:
    """Get the total price in rupees for a quantity of one stationery item.

    Args:
        item: Catalog item, e.g. "notebook", "pen pack", "a4 paper ream",
              "geometry box" or "scientific calculator"
        qty: How many the student wants
    """
    price = ITEMS.get(item.lower().strip())
    if price is None:
        return f"'{item}' is not in our catalog. We have: {', '.join(ITEMS)}."
    return f"{qty} x {item} = Rs {price * qty}"

@tool
def is_open(day: str) -> str:
    """Check the store's opening hours for a day of the week, e.g. "sunday"."""
    hours = HOURS.get(day.lower().strip())
    return f"Open {hours} on {day}." if hours else f"'{day}' is not a day of the week."

@tool
def search_faq(question: str) -> str:
    """Search the Campus Stationery Store's policies and FAQs: delivery, payment,
    cancellation, custom printing, returns, warranty, stock and bills.
    Use for any question about rules or policies, not for prices or opening hours."""
    results = faq.query(query_texts=[question], n_results=3)
    return "\n".join(results["documents"][0])


# ---- Day 9 adapters: Google Sheets (records) and Gmail (invoice copy) ----
import logging, smtplib
from email.message import EmailMessage
import gspread

log = logging.getLogger("team")

gc = gspread.service_account(filename="credentials.json")
sheet = gc.open_by_key(os.environ["SHEET_ID"]).sheet1

def save_order(order: dict) -> None:
    row = [order["name"], order["item"], order["qty"], order["date"], order["urgent"], order["total"]]
    try:
        sheet.append_row(row)
        log.info("sheets: row added for %s", order["name"])
    except Exception:
        log.exception("Sheets failed; saved to CSV instead")
        save_order_csv(order)

def send_email(to: str, subject: str, body: str) -> None:
    msg = EmailMessage()
    msg["From"], msg["To"], msg["Subject"] = os.environ["GMAIL_ADDRESS"], to, subject
    msg.set_content(body)
    try:
        with smtplib.SMTP_SSL("smtp.gmail.com", 465) as server:
            server.login(os.environ["GMAIL_ADDRESS"], os.environ["GMAIL_APP_PASSWORD"])
            server.send_message(msg)
        log.info("gmail: sent '%s'", subject)
    except Exception:
        log.exception("Email failed")       # the order is already saved; don't stop the team
