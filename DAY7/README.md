# 🛡️ Day 7: VS Code, Hand-offs & Owner Approval

Comprehensive guide and verified implementation details for **Day 7** of the Agentic AI Workshop — migrating **BrightPage Stationery & Office Supplies** from Colab notebooks to a structured VS Code Python project with a **LangGraph** human-in-the-loop approval gate (`interrupt()` / `Command(resume=...)`).

---

## 🎯 Task Overview
Move out of notebooks into modular `.py` files, split responsibilities between **Sales & Support** (extracting and validating orders) and **Operations** (saving approved orders), and enforce owner approval structurally in the graph so nothing is saved without a `yes`.

- **Project Files:**
  - [`tools.py`](file:///c:/Users/ramuv/AgenticAI/DAY7/tools.py) — `ChatGroq` (`openai/gpt-oss-20b`), `STATIONERY_CATALOGUE`, `calculate_order_totals()`, and `save_order()` to `data/orders.csv`.
  - [`graph.py`](file:///c:/Users/ramuv/AgenticAI/DAY7/graph.py) — `StationeryOrder` Pydantic model, `BrightPageState`, 4-node approval graph (`sales` → `owner_approval` → `operations` / `decline`) compiled with `InMemorySaver()`.
  - [`app.py`](file:///c:/Users/ramuv/AgenticAI/DAY7/app.py) — Interactive CLI loop handling `__interrupt__` and `Command(resume=...)`.
  - [`test_graph.py`](file:///c:/Users/ramuv/AgenticAI/DAY7/test_graph.py) — Automated verification suite (**4/4 passing**).
  - [`requirements.txt`](file:///c:/Users/ramuv/AgenticAI/DAY7/requirements.txt) & [`.gitignore`](file:///c:/Users/ramuv/AgenticAI/DAY7/.gitignore)
- **Domain:** BrightPage Stationery & Office Supplies

---

## 🧠 Core Engineering Concepts

### 1. VS Code Project & Virtual Environment
- Replaced notebook cells with modular Python files (`tools.py`, `graph.py`, `app.py`).
- Secrets are loaded from `.env` via `python-dotenv`, and `.gitignore` prevents `.env`, `.venv/`, and `__pycache__/` from ever being committed.

### 2. Hand-off Through Shared State (`BrightPageState`)
- `sales` extracts a validated `StationeryOrder` (`customer_name`, `item`, `qty`, `delivery_type`, `delivery_date`, `notes`) and computes `unit_price`, `discount`, `delivery_fee`, and `total` before writing `state["order"]`.
- `operations` reads the already-validated `order` dictionary without re-parsing raw text.

### 3. Human-in-the-Loop (`interrupt` & `Command(resume=...)`)
- `owner_approval` calls `interrupt({"question": "Approve this BrightPage Stationery order?", "order": state["order"]})` and pauses execution under the `thread_id`.
- Resuming with `Command(resume="yes")` routes to `operations` (saves to `data/orders.csv` and confirms); `"no"` routes to `decline` (no row written).
- `save_order()` lives strictly in `operations` (never before `interrupt()`), preventing duplicate writes when the paused node replays on resume.

---

## 🧪 Running & Verification

```powershell
# Activate root virtual environment
cd C:\Users\ramuv\AgenticAI\DAY7
..\.venv\Scripts\python.exe test_graph.py

# Run interactive CLI
..\.venv\Scripts\python.exe app.py
```

**Test Results (`4/4` PASS):**
- **YES path**: Ravi's 2 spiral notebooks (`Rs 210`) confirmed and saved to `data/orders.csv`.
- **NO path**: Priya's 3 A4 copier paper reams politely declined; CSV unchanged.
- **Invalid item**: `"2 scientific calculators"` blocked by Pydantic/LLM validation at `sales` before `owner_approval`.
- **Break-on-purpose (explained)**: Documented why placing `save_order()` above `interrupt()` causes double-saving before approval.
