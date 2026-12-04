"""
eval.py — Person C
Runs the agent on the test sets and builds the comparison table: B1 vs B2 vs agent.

Every system is judged the same way: its recommended places are re-checked with the
independent check_plan against the GOLD constraints of the test set (not the system's
own parse), and its final status is compared with the expected status written before
any run.

Run from the repo root:
    python -m src.eval run-agent            # run the agent on R01-R20, save traces
    python -m src.eval run-agent R07 R09    # selected requests
    python -m src.eval                      # build reports/results.csv + results.md
"""

import json
import sys
import time

import pandas as pd

from src.baselines import constraints_match, load_tests
from src.checks import check_plan
from src.contract import ROOT, TRACES_DIR

REPORTS = ROOT / "reports"
SYSTEMS = ["b1", "b2", "agent"]
# Course reference rates (USD per million tokens), used for every model call.
PRICE_IN, PRICE_OUT = 0.30, 2.50


# ---------------------------------------------------------------------------
# Running the agent (Person B's run_agent) with a simulated user
# ---------------------------------------------------------------------------
def simulated_user(test: dict, log: list):
    """ask_user replacement for automated runs: answers with the scripted reply.

    In the live demo, run_agent uses input() and waits for a real person.
    """
    def ask(question: str) -> str:
        reply = test.get("clarification_reply") or "Je ne sais pas."
        log.append({"question": question, "reply": reply, "user_reply_source": "simulated"})
        return reply
    return ask


def run_agent_on(test: dict) -> None:
    import src.loop as loop
    from src.loop import run_agent
    loop.PACE_SECONDS = getattr(loop, "PACE_SECONDS", 0) or 4.5  # free tier: about 15 requests/min

    asked: list = []
    start = time.perf_counter()
    result, trace = run_agent(test["request"], ask_user=simulated_user(test, asked))
    seconds = time.perf_counter() - start
    TRACES_DIR.mkdir(parents=True, exist_ok=True)
    (TRACES_DIR / f"{test['id']}_agent.json").write_text(json.dumps(
        {"result": result, "trace": trace, "clarifications": asked,
         "wall_seconds": round(seconds, 2)}, ensure_ascii=False, indent=2, default=str),
        encoding="utf-8")
    print(f"{test['id']} {result.get('status')} places={result.get('place_ids')} {seconds:.1f}s")


# ---------------------------------------------------------------------------
# Scoring one run (same rules for every system)
# ---------------------------------------------------------------------------
def _sum_or_unknown(values):
    """Sum token counts; any unknown (None) makes the total unknown, never 0."""
    values = list(values)
    return None if any(v is None for v in values) else sum(values)


def score(test: dict, system: str, run: dict) -> dict:
    result, trace = run["result"], run.get("trace", [])
    gold = test["expected_constraints"]
    status = result.get("status")
    place_ids = result.get("place_ids") or []

    if system == "b1":
        # Re-check B1's matched places with the CURRENT check_plan, like every system;
        # keep only the "not in data" messages from the original run.
        not_in_db = result.get("n_not_in_db", 0)
        violations = [v for v in result.get("violations", []) if "not found in the Acceslibre" in v]
        if gold and place_ids:
            violations += check_plan(gold, place_ids)
    else:
        not_in_db = 0
        violations = check_plan(gold, place_ids) if gold and place_ids else []

    if not place_ids and not not_in_db:
        passes = None                      # nothing recommended
    elif gold is None:
        passes = None                      # nothing to check against (out of scope)
    else:
        passes = not violations

    correct = status in test["expected_status"] and (
        status != "completed" or passes is True)

    if system == "agent":
        model_calls = [s for s in trace if "model" in s]
        tokens_in = _sum_or_unknown(s.get("tokens_in") for s in model_calls)
        tokens_out = _sum_or_unknown(s.get("tokens_out") for s in model_calls)
        seconds = run.get("wall_seconds") or sum(s.get("seconds") or 0 for s in trace)
        wait = sum(s.get("wait_seconds") or 0 for s in trace)
        attempts = sum(1 for s in trace
                       if s.get("action") in ("select", "revise") or "select" in str(s.get("action", "")))
        clarified = bool(run.get("clarifications"))
        parse_ok = constraints_match(result.get("constraints"), gold)
        n_calls = len(model_calls)
    else:
        tokens_in, tokens_out = result.get("tokens_in"), result.get("tokens_out")
        seconds, wait = result.get("seconds"), 0.0
        attempts, clarified = (1 if system == "b1" else 0), False
        parse_ok = result.get("parse_correct")
        n_calls = 1 if system == "b1" else 0

    cost = (None if tokens_in is None or tokens_out is None
            else tokens_in / 1e6 * PRICE_IN + tokens_out / 1e6 * PRICE_OUT)
    return {
        "id": test["id"], "set": "paraphrase" if test["id"] >= "R13" else "main",
        "type": test["type"], "system": system, "expected": "/".join(test["expected_status"]),
        "status": status, "correct": correct, "passes_check": passes,
        "n_places": len(place_ids) + not_in_db, "not_in_data": not_in_db,
        "n_violations": len(violations), "parse_correct": parse_ok,
        "clarification_asked": clarified, "attempts": attempts, "model_calls": n_calls,
        "tokens_in": tokens_in, "tokens_out": tokens_out, "cost_usd": cost,
        "seconds": seconds, "wait_seconds": wait,
    }


# ---------------------------------------------------------------------------
# Building the tables
# ---------------------------------------------------------------------------
def build_table() -> pd.DataFrame:
    rows = []
    for test in load_tests():
        for system in SYSTEMS:
            path = TRACES_DIR / f"{test['id']}_{system}.json"
            if path.exists():
                rows.append(score(test, system, json.loads(path.read_text(encoding="utf-8"))))
    return pd.DataFrame(rows)


def summarise(df: pd.DataFrame) -> pd.DataFrame:
    def agg(g: pd.DataFrame) -> pd.Series:
        checked = g["passes_check"].dropna()
        parsed = g["parse_correct"].dropna()
        known_cost = g["cost_usd"].dropna()
        return pd.Series({
            "requests": len(g),
            "correct": f"{int(g['correct'].sum())}/{len(g)}",
            "plans passing check": f"{int(checked.sum())}/{len(checked)}" if len(checked) else "n/a",
            "places not in data": int(g["not_in_data"].sum()),
            "parse correct": f"{int(parsed.sum())}/{len(parsed)}" if len(parsed) else "n/a",
            "clarifications": int(g["clarification_asked"].sum()),
            "model calls / request": round(g["model_calls"].mean(), 1),
            "tokens in+out / request": ("unknown" if g["tokens_in"].isna().any()
                                        else round((g["tokens_in"] + g["tokens_out"]).mean())),
            "cost USD (total)": ("unknown" if len(known_cost) < len(g)
                                 else f"{known_cost.sum():.5f}"),
            "seconds / request": round(pd.to_numeric(g["seconds"]).mean(), 2),
            "wait seconds (total)": round(g["wait_seconds"].sum(), 1),
        })

    parts = []
    for name, sub in [("all", df), ("main R01-R12", df[df["set"] == "main"]),
                      ("paraphrase R13-R20", df[df["set"] == "paraphrase"])]:
        if sub.empty:
            continue
        s = sub.groupby("system", sort=False).apply(agg, include_groups=False)
        s = s.reset_index()
        s.insert(0, "set", name)
        parts.append(s)
    return pd.concat(parts, ignore_index=True)


def main() -> None:
    df = build_table()
    if df.empty:
        print("No traces found in reports/traces/. Run the baselines first.")
        return
    summary = summarise(df)
    REPORTS.mkdir(exist_ok=True)
    df.to_csv(REPORTS / "results_per_request.csv", index=False)
    summary.to_csv(REPORTS / "results.csv", index=False)
    md = ["# Results: baselines vs agent", "",
          "Same held-out requests for every system; expected outcomes committed before any run.",
          "Correct = expected final status AND every recommended place passes check_plan "
          "(gold constraints). Clarification replies in automated runs are simulated "
          "(scripted in the test files). Unknown token usage is reported as unknown.", "",
          summary.to_markdown(index=False), "", "## Per request", "",
          df[["id", "system", "expected", "status", "correct", "passes_check",
              "n_violations", "parse_correct", "seconds"]].to_markdown(index=False)]
    (REPORTS / "results.md").write_text("\n".join(md), encoding="utf-8")
    print(summary.to_string(index=False))
    print("\nSaved reports/results.csv, reports/results_per_request.csv, reports/results.md")


if __name__ == "__main__":
    args = sys.argv[1:]
    if args and args[0] == "run-agent":
        for test in load_tests(args[1:]):
            run_agent_on(test)
    else:
        main()
