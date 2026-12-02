# Agentic AI — Day 8: An AI Workforce with a Supervisor

**Project:** Campus Stationery Store AI Assistant

On Day 7 we built two roles with the store owner's approval between them. Today the store gets its **full AI team** — **Marketing**, **Sales & Support** and **Operations** — managed by a **supervisor** that decides who works next. One student message now travels the whole way: **enquiry → quote → owner approval → order → invoice**.

---

## 📋 Table of Contents
1. [Design from the Owner's Problems](#1-design-from-the-owners-problems)
2. [Role Cards](#2-role-cards)
3. [The Shared-State Contract](#3-the-shared-state-contract)
4. [Project Structure for a Team](#4-project-structure-for-a-team)
5. [The Supervisor Pattern](#5-the-supervisor-pattern)
6. [How the Supervisor Decides](#6-how-the-supervisor-decides)
7. [Loops and the Recursion Limit](#7-loops-and-the-recursion-limit)
8. [Logging and the Full Flow](#8-logging-and-the-full-flow)
9. [Setup and Running](#9-setup-and-running)
10. [Sign-off Tests](#10-sign-off-tests)
11. [Break It On Purpose](#11-break-it-on-purpose)
12. [Pushing to GitHub Safely](#12-pushing-to-github-safely)
13. [Summary](#13-summary)

---

## 1. Design from the Owner's Problems

Start with where the owner loses time or money. Group the problems; each group becomes one role.

| Owner's problem | Group | Role |
|---|---|---|
| "I never have time to post exam-season stock updates and offers" | Bringing students in | **Marketing** |
| "I answer the same questions all day: price, timings, stock" | Talking to students | **Sales & Support** |
| "Orders get lost in WhatsApp chats; I note them in a register" | Talking to students | **Sales & Support** |
| "I write bills late at night" | Recording and delivering | **Operations** |

Three clear roles beat five vague ones. Each role's job fits in one sentence.

---

## 2. Role Cards

| | Marketing | Sales & Support | Operations |
|---|---|---|---|
| **Job** | Draft posts and offers for the owner | Answer students; collect complete orders | Save approved orders; write invoices |
| **Tools** | None (writing only) | `get_price`, `is_open`, `search_faq` | `save_order` |
| **Reads** | `message` | `message` | `order` |
| **Writes** | `post`, `reply` | `reply`, `order` | `invoice`, `reply` |
| **Needs approval?** | Yes, before posting | Only for discounts | Yes, before saving (owner-approval step) |
| **Never** | Invent prices or offers | Promise pickup times; save orders | Talk to students about anything except the confirmation |

---

## 3. The Shared-State Contract

Every key in the state has one clear writer. Other agents only read it.

```python
class TeamState(TypedDict, total=False):
    message: str      # written by: the app          read by: supervisor, sales, marketing
    reply: str        # written by: each agent        read by: the app (sent to the student)
    order: dict       # written by: sales ONLY        read by: owner_approval, operations
    approved: bool    # written by: owner_approval    read by: supervisor
    invoice: str      # written by: operations ONLY   read by: the app
    post: str         # written by: marketing ONLY    read by: the owner
    done: list        # each agent adds its name      read by: supervisor
    next: str         # written by: supervisor ONLY   read by: the routing edge
```

The `done` list tells the supervisor which agents have already worked on this request.

---

## 4. Project Structure for a Team

One file per job. Imports go one way only: **tools ← agents ← team ← app**.

```
Day-8/
├── app.py            # runs the team; handles owner approval in the terminal
├── team.py           # TeamState, supervisor, the graph
├── agents.py         # marketing, sales, owner_approval, operations, decline
├── tools.py          # llm, ITEMS, get_price, is_open, search_faq, save_order
├── requirements.txt  · .env · .gitignore
├── data/             # orders.csv, chroma/
└── team.log          # what every agent did (created when you run the app)
```

**Store catalog** (prices per unit): notebook Rs 60 · pen pack Rs 50 · A4 paper ream Rs 350 · geometry box Rs 180 · scientific calculator Rs 750.

---

## 5. The Supervisor Pattern

After every step the supervisor looks at the state and decides who works next, or that the job is finished. Every agent reports back to it.

```mermaid
flowchart TD
    START([START]) --> sup{"supervisor<br>who works next?"}
    sup -- marketing --> mkt["marketing<br>(draft post)"]
    sup -- sales --> sal["sales<br>(answer / collect order)"]
    sup -- operations --> own["owner_approval<br>(interrupt)"]
    sup -- FINISH --> END_NODE([END])
    own -- approved --> ops["operations<br>(save + invoice)"]
    own -- declined --> dec["decline"]
    mkt --> sup
    sal --> sup
    ops --> sup
    dec --> sup
```

**Safety rule in the graph:** choosing `operations` always routes through `owner_approval` first. The supervisor cannot send an order to be saved without the owner's yes.

---

## 6. How the Supervisor Decides

Rules in code first (certain, free, instant). The model is asked only when judgement is needed, and it must answer from a fixed list plus a short reason.

```python
if "approved" in state:                          nxt, why = "FINISH", "order handled"
elif "marketing" in done:                        nxt, why = "FINISH", "post drafted"
elif "sales" in done and not state.get("order"): nxt, why = "FINISH", "student answered"
else:  # judgement: which job is this?
    d = decider.invoke([...])                    # Decision(next=Literal[...], reason=str)
```

The `reason` goes into `team.log`, so "it went wrong" becomes "it thought this was an owner request".

---

## 7. Loops and the Recursion Limit

A supervisor graph is a loop. If it keeps choosing agents it never ends, burning tokens while the student waits. Three habits prevent this: the `done` list, code rules that finish, and agents that act once per request. The recursion limit is the last safety net:

```python
config = {"configurable": {"thread_id": tid}, "recursion_limit": 15}   # NOT inside "configurable"
try:
    result = graph.invoke({"message": msg, "done": []}, config)
except GraphRecursionError:
    print("Bot: Sorry, that took longer than expected. The owner will reply personally.")
```

A normal request takes about 6–8 steps, so 15 leaves room but catches a runaway loop quickly.

---

## 8. Logging and the Full Flow

Every agent writes one line per decision or action, to the screen and to `team.log`:

```python
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s",
                    handlers=[logging.FileHandler("team.log"), logging.StreamHandler()])
```

Example of what `team.log` looks like for one order (illustrative):
```
supervisor -> sales (student wants to order)
sales: order={'name': 'Ravi', 'item': 'notebook', 'qty': 5, ..., 'total': 300}
supervisor -> operations (complete order)
owner_approval: approved=True
operations: saved and invoiced Rs 300
supervisor -> FINISH (order handled)
```
**Never log** API keys or full phone numbers.

---

## 9. Setup and Running

> Day 8 **replaces** `tools.py` and `app.py` and adds `agents.py` and `team.py`. Day 7's `graph.py` and tests import things from the old `tools.py`, so work in a **separate `Day-8` folder** (copy your Day-7 folder, or start fresh) rather than overwriting Day 7.

1. **Put the four `.py` files in the `Day-8` folder**: `tools.py`, `agents.py`, `team.py`, `app.py`.
2. **Add ChromaDB to `requirements.txt`** (new in Day 8):
   ```
   langchain>=0.3.0
   langchain-groq>=0.2.0
   langgraph>=0.2.0
   chromadb
   pydantic>=2.7.0
   python-dotenv>=1.0.0
   typing-extensions>=4.10.0
   ```
3. **Create the environment and install** (PowerShell):
   ```powershell
   python -m venv .venv
   .venv\Scripts\activate
   pip install -r requirements.txt
   ```
4. **Add your Groq key** — copy `.env.example` to `.env` and put a real key in it:
   ```env
   GROQ_API_KEY=gsk_your_real_key_here
   ```
   Day 8 needs a **real key**: the supervisor, sales and marketing agents all call the LLM (there is no offline fallback like on Day 7).
5. **Run the team**:
   ```powershell
   python app.py
   ```

---

## 10. Sign-off Tests

Run these five checks as the store owner (the multi-agent sign-off):

| # | Type this | Expected |
|---|---|---|
| 1 | `Do you deliver to the hostel?` | Sales answers from the FAQ, then FINISH. **No approval asked.** |
| 2 | `I'm Ravi, 5 notebooks for tomorrow` | sales → owner approval → type `yes` → operations → invoice (Total Rs 300). A new row appears in `data/orders.csv`. |
| 3 | Same order, answer `no` | decline reply. `data/orders.csv` does **not** change. |
| 4 | `Owner: write a post about our exam-season geometry boxes` | marketing → draft post for review. No approval prompt. |
| 5 | Open `team.log` | Every step and the supervisor's reasons are there. |

---

## 11. Break It On Purpose

Prove why the safeguards exist:

1. In `team.py`, delete the three code rules in `supervisor()` (keep only the model call).
2. In `app.py`, set `"recursion_limit": 6`.
3. Run an order (test 2) and open `team.log`.

**What to look for:** without the rules the model is asked after *every* step, so the supervisor can send work to the same agent again and again. When the step count hits the limit, LangGraph raises `GraphRecursionError` and the bot gives the polite "owner will reply personally" message. `team.log` shows the repeated `supervisor -> ...` lines with the reasons. Restore the rules and the limit of 15 afterwards.

---

## 12. Pushing to GitHub Safely

Add these lines to `.gitignore` before committing:
```gitignore
.env
.venv/
__pycache__/
data/*.csv
data/chroma/
team.log
```
Then check `git status`: **`.env`, `.venv/` and `team.log` must not appear** (the log can contain student names).

---

## 13. Summary

| Idea | One line | Analogy |
|---|---|---|
| Design from problems | Pain points → groups → roles | Diagnose before prescribing |
| Role cards | Job, tools, reads, writes, approval, never | Cricket team sheet |
| State contract | One writer per important key | Attendance register |
| Project structure | tools → agents → team → app | Labelled kitchen stations |
| Supervisor | Decides who's next; everyone reports back | Cricket captain |
| Deciding | Code rules first, model for judgement | Traffic signal + police officer |
| Recursion limit | Stop runaway loops; catch the error politely | A fuse |
| Logging | Every decision and reason, in a file | Aeroplane black box |
