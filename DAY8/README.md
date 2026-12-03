# 🤝 Day 8: An AI Workforce with a Supervisor

Comprehensive guide and verified implementation details for **Day 8** of the Agentic AI Workshop — scaling **BrightPage Stationery & Office Supplies** into a multi-agent team (**Marketing**, **Sales & Support**, **Operations**) coordinated by a **Supervisor** with deterministic code rules, `ChromaDB` persistence, `recursion_limit` safety, and `team.log` auditing.

---

## 🎯 Task Overview
Design role cards and a strict shared-state contract (`TeamState`), build a hub-and-spoke supervisor graph where every worker reports back to `supervisor`, keep `operations` gated behind `owner_approval`, and verify all paths with automated sign-off tests.

- **Project Files:**
  - [`tools.py`](file:///c:/Users/ramuv/AgenticAI/DAY8/tools.py) — `ChatGroq` (`openai/gpt-oss-20b`), `STATIONERY_CATALOGUE`, `BRIGHTPAGE_HOURS`, 16 `BRIGHTPAGE_FAQS` in persistent `ChromaDB` (`data/chroma/`), `@tool` functions (`get_price`, `is_open`, `search_faq`), `calculate_order_totals()`, and `save_order()`.
  - [`agents.py`](file:///c:/Users/ramuv/AgenticAI/DAY8/agents.py) — `StationeryOrder`, `OrderCheck`, `sales` (ReAct agent + structured check), `marketing` (promotional draft posts), `owner_approval` (`interrupt`), `operations` (save + invoice), and `decline`.
  - [`team.py`](file:///c:/Users/ramuv/AgenticAI/DAY8/team.py) — `TeamState` contract (one writer per key), `Decision`, `supervisor` (hard code rules first, LLM judgement second), and compiled `StateGraph` with `InMemorySaver()`.
  - [`app.py`](file:///c:/Users/ramuv/AgenticAI/DAY8/app.py) — Interactive CLI with `recursion_limit=15`, `GraphRecursionError` handling, and `team.log` output.
  - [`test_team.py`](file:///c:/Users/ramuv/AgenticAI/DAY8/test_team.py) — Automated 5-scenario sign-off suite (**5/5 passing**).
  - [`requirements.txt`](file:///c:/Users/ramuv/AgenticAI/DAY8/requirements.txt) & [`.gitignore`](file:///c:/Users/ramuv/AgenticAI/DAY8/.gitignore)
- **Domain:** BrightPage Stationery & Office Supplies

---

## 🧠 Core Engineering Concepts

### 1. Role Cards & Shared-State Contract (`TeamState`)
| Key | Writer | Readers |
|-----|--------|---------|
| `message` | `app.py` | `supervisor`, `sales`, `marketing` |
| `reply` | Active worker (`sales` / `marketing` / `operations` / `decline`) | `app.py` |
| `order` | `sales` ONLY | `owner_approval`, `operations` |
| `approved` | `owner_approval` ONLY | `supervisor`, `after_approval` |
| `invoice` | `operations` ONLY | `app.py` |
| `post` | `marketing` ONLY | Owner |
| `done` | Appended by workers | `supervisor` |
| `next` | `supervisor` ONLY | `route` edge |

### 2. Hybrid Supervisor Routing & Loop Safety
- **Deterministic Code Rules First:** Finishes immediately (`"FINISH"`) when `"approved" in state`, `"marketing" in done`, or `"sales" in done and not state.get("order")`.
- **LLM Judgement Fallback:** Uses `Decision` (`Literal["marketing", "sales", "operations", "FINISH"]` + `reason`) only for ambiguous routing.
- **Safety Net:** `recursion_limit=15` at top-level invoke config catches runaway loops via `GraphRecursionError` with a polite fallback reply.

### 3. Persistent Logging (`team.log`)
- Logs every supervisor decision (`supervisor -> next (reason)`), order extraction, owner approval, and invoice generation to `team.log` (excluded from Git via `.gitignore`).

---

## 🧪 Running & Verification

```powershell
cd C:\Users\ramuv\AgenticAI\DAY8
..\.venv\Scripts\python.exe test_team.py

# Interactive CLI
..\.venv\Scripts\python.exe app.py
```

**Test Results (`5/5` PASS):**
1. **FAQ question** (`"Do you deliver within the city?"`) → `sales` → `FINISH` (no approval).
2. **Order + YES** (Ravi, 2 spiral notebooks) → `sales` → `owner_approval` (`yes`) → `operations` → invoice + row saved to `data/orders.csv`.
3. **Order + NO** (Priya, 3 A4 copier paper reams) → `sales` → `owner_approval` (`no`) → `decline` → CSV unchanged.
4. **Owner marketing request** (`"Owner: write a Diwali offer post..."`) → `marketing` → draft post → `FINISH`.
5. **Logging & recursion safety** → Verified `team.log` entries and `GraphRecursionError` handling at `recursion_limit=2`.
