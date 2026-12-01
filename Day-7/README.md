# Agentic AI — Day 7: VS Code, Hand-offs, and Owner Approval (Human-in-the-Loop)

**Project:** Campus Stationery Store AI Assistant

This project moves our agent out of a single Colab notebook into a standalone local project built with **VS Code**, **LangGraph**, **Pydantic**, and a virtual environment. It models the order pipeline of a **campus stationery store**: a student-facing Sales Assistant takes the order, a **Store Owner Approval** gate (`interrupt()`) checks it, and Store Operations records it only after approval.

---

## 📋 Table of Contents
1. [Project Setup (Colab → VS Code)](#1-project-setup-colab--vs-code)
2. [Role Split: Sales vs Operations](#2-role-split-sales-vs-operations)
3. [The Hand-off: Pydantic State Schema](#3-the-hand-off-pydantic-state-schema)
4. [Four-Node Approval Graph](#4-four-node-approval-graph)
5. [Testing the Yes & No Paths](#5-testing-the-yes--no-paths)
6. [Break-It-On-Purpose Experiment](#6-break-it-on-purpose-experiment)
7. [Running the Application](#7-running-the-application)

---

## 1. Project Setup (Colab → VS Code)

### Project Layout
```
Campus-Stationery-Assistant/
├── .env.example        # Sanitized template for environment configuration
├── .gitignore          # Excludes .env, .venv/, __pycache__/, and data/*.csv
├── requirements.txt    # Dependencies (langchain, langgraph, pydantic, etc.)
├── tools.py            # Item catalog, pricing, CSV persistence, offline fallback extractor
├── graph.py            # LangGraph StateGraph, nodes, edges, InMemorySaver checkpointer
├── app.py              # Interactive CLI with interrupt handling and resume command
├── test_graph.py       # Automated tests for YES, NO, and validation flows
├── break_it_test.py    # Experiment showing the interrupt-replay side effect
├── data/.gitkeep       # Keeps the data folder in Git; orders.csv is generated at runtime
└── README.md
```

### Git & Secrets Safety
Create `.gitignore` **before** the first commit so that `.env` (your API key) and `.venv/` are never pushed to GitHub:
```gitignore
.env
.env.*
!.env.example
.venv/
__pycache__/
data/*.csv
!data/.gitkeep
```

---

## 2. Role Split: Sales vs Operations

One agent that chats, prices, authorizes, and writes records is risky. We split the work into two roles with a human gate between them:

1. **Role 1 — Sales Assistant:** talks to the student, understands the request, and prepares a validated draft order with catalog pricing.
2. **Role 2 — Store Operations:** receives only owner-approved orders and records them for packing and pickup.

**Why split?**
- **Different permissions:** chatting with students vs. writing store records.
- **Different prompts:** friendly and flexible vs. strict and rule-bound.
- **Human checkpoint:** unapproved promises (stock, price, pickup time) cost the store real money.

### Store Catalog (prices per unit)
| Item | Price (Rs) |
|---|---|
| notebook | 60 |
| pen pack | 50 |
| a4 paper ream | 350 |
| geometry box | 180 |
| scientific calculator | 750 |

---

## 3. The Hand-off: Pydantic State Schema

Roles communicate through shared, typed state. The "baton" passed from Sales to Operations is the validated `StationeryOrder`.

```python
class StationeryOrder(BaseModel):
    name: str
    item: Literal["notebook", "pen pack", "a4 paper ream", "geometry box", "scientific calculator"]
    qty: int = Field(ge=1, le=500)
    date: str
    urgent: bool = False
```

```python
class StoreState(TypedDict, total=False):
    message: str     # student's raw message
    order: dict      # draft prepared by Sales (includes total)
    approved: bool   # owner's decision
    reply: str       # final message to the student
```

Items outside the catalog (e.g. "gaming laptop") or invalid quantities (0, negative) are **rejected by Pydantic before the owner is ever asked**.

---

## 4. Four-Node Approval Graph

```mermaid
flowchart LR
    START([START]) --> sales["sales<br>(Order intake & pricing)"]
    sales --> owner["owner_approval<br>(interrupt)"]
    owner -- "approved == True" --> ops["operations<br>(save_order)"]
    owner -- "approved == False" --> dec["decline<br>(polite reply)"]
    ops --> END_NODE([END])
    dec --> END_NODE
```

1. **`sales`** — parses the message into `StationeryOrder` (Groq LLM structured output, or the offline fallback extractor), then computes `total = catalog price × qty`. Price always comes from the catalog, never from the LLM.
2. **`owner_approval`** — calls `interrupt(...)`. The graph pauses, state is checkpointed, and control returns to the caller.
3. **`operations`** — runs only after approval. Calls `save_order()` to append to `data/orders.csv` and returns the confirmation.
4. **`decline`** — runs when the owner says no. Sends a polite reply and writes nothing.

---

## 5. Testing the Yes & No Paths

| Test | Input | Expected |
|---|---|---|
| YES path | `I am Ravi, 5 notebooks for tomorrow` | Pauses at interrupt; total = Rs 300; after `yes`, reply "Confirmed, Ravi!" and CSV grows by exactly 1 row |
| NO path | `I am Priya, 1 scientific calculator for Friday` | Pauses at interrupt; after `no`, decline reply and CSV row count unchanged |
| Invalid item | `item="gaming laptop"` | Pydantic `ValidationError` before the owner is asked |
| Invalid qty | `qty=0` | Pydantic `ValidationError` |

Run:
```powershell
.venv\Scripts\python test_graph.py
```
Expected output:
```
--- Running Campus Stationery Approval Graph Automated Tests ---
 [PASS] test_pydantic_invalid_item_rejected succeeded!
 [PASS] test_invalid_quantity_rejected succeeded!
 [PASS] test_yes_approval_path succeeded!
 [PASS] test_no_decline_path succeeded!

All automated tests passed successfully!
```

---

## 6. Break-It-On-Purpose Experiment

In `break_it_test.py`, `save_order()` is deliberately placed **above** `interrupt()`:

```python
def buggy_owner_approval(state):
    save_order(state["order"], path=BREAK_CSV)   # BUG: side effect before approval
    decision = interrupt({"question": "Approve this stationery order?", "order": state["order"]})
    return {"approved": str(decision).strip().lower() in ("yes", "y")}
```

Run:
```powershell
.venv\Scripts\python break_it_test.py
```

| Moment | Rows in `data/break_test_orders.csv` |
|---|---|
| Graph paused at interrupt (owner has not answered) | **1** |
| After approving once with `Command(resume="yes")` | **2** |

**Why this happens**
1. **Premature write:** `save_order()` runs before the owner decides. If the owner says "no", an unapproved order is already stored.
2. **Replay on resume:** when resumed, LangGraph re-runs the paused node from its first line. `save_order()` runs a second time → duplicate row for one order.

**The fix:** keep nodes that contain `interrupt()` free of side effects. All writes (database, email, billing) belong in a downstream node (`operations`) reached only through the `approved == True` edge.

---

## 7. Running the Application

1. **Create & activate the virtual environment**
   ```powershell
   python -m venv .venv
   .venv\Scripts\activate          # macOS/Linux: source .venv/bin/activate
   pip install -r requirements.txt
   ```
2. **Configure credentials** — copy `.env.example` to `.env` and add your Groq key:
   ```env
   GROQ_API_KEY=gsk_your_groq_api_key_here
   ```
   (Without a real key, the app uses the built-in offline extractor, so it still runs.)
3. **Launch the CLI**
   ```powershell
   python app.py
   ```

Sample session:
```
Student (or 'quit'): I am Ravi, 5 notebooks for tomorrow

--------------------------------------------------
 [STORE OWNER APPROVAL REQUEST]
 Student : Ravi
 Item    : 5 x notebook
 Pickup  : tomorrow
 Urgent  : False
 Total   : Rs 300
--------------------------------------------------
OWNER: Approve this order? (yes / no): yes

Bot: Confirmed, Ravi! 5 x notebook will be ready for pickup on tomorrow. Total: Rs 300.
```
