"""
baselines.py — Person C
Baselines compared with the agent on the same 12 test requests (data/test_requests.json).

B1  LLM only: Gemini recommends places from its own knowledge, with no tools and no data.
    The places it names are then looked up in marseille_places.csv and checked with the
    same independent check_plan as the agent (using the gold constraints of the test set).
    Question it answers: are tools and checks needed at all?

B2  No LLM: keyword parsing + pandas filter (added next).

Run from the repo root:
    python -m src.baselines            # all 12 requests, B1
    python -m src.baselines R01 R07    # selected requests
"""

import difflib
import json
import os
import sys
import time
import unicodedata

import pandas as pd
from dotenv import load_dotenv

from src.contract import LANDMARKS, PLACES_CSV, ROOT, TEST_REQUESTS, TRACES_DIR
from src.checks import check_plan

# TODO: switch to Person B's client (src/llm.py) once pushed, so all systems share
# the same model, retries and cache.
MODEL = "gemini-3.5-flash-lite"
CACHE_DIR = ROOT / "reports" / "cache"
MAX_RETRIES = 4

B1_SYSTEM = (
    "You help wheelchair users find accessible places in Marseille, France. "
    "Recommend real places that match the request: exactly one place per type of place "
    "requested (e.g. one cafe and one museum), in visiting order, like the agent does. "
    "Answer in the language of the request. "
    "If you cannot recommend any place, return an empty list and explain why in 'note'."
)

B1_SCHEMA = {
    "type": "object",
    "properties": {
        "places": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "name": {"type": "string"},
                    "address": {"type": "string"},
                    "reason": {"type": "string"},
                },
                "required": ["name", "address", "reason"],
            },
        },
        "note": {"type": "string"},
    },
    "required": ["places", "note"],
}


# ---------------------------------------------------------------------------
# Model call (retries + disk cache + usage logging)
# ---------------------------------------------------------------------------
def _call_gemini(system: str, user: str, schema: dict, cache_key: str) -> dict:
    """Call Gemini once (or read the cached answer). Returns a trace-ready dict."""
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    cache_file = CACHE_DIR / f"{cache_key}.json"
    if cache_file.exists():
        cached = json.loads(cache_file.read_text(encoding="utf-8"))
        cached["from_cache"] = True
        return cached

    from google import genai
    from google.genai import types

    load_dotenv(ROOT / ".env")
    client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])
    config = types.GenerateContentConfig(
        system_instruction=system,
        response_mime_type="application/json",
        response_json_schema=schema,
    )

    start = time.perf_counter()
    for attempt in range(MAX_RETRIES):
        try:
            response = client.models.generate_content(model=MODEL, contents=user, config=config)
            break
        except Exception as exc:  # 429 / 503 on the free tier
            if attempt == MAX_RETRIES - 1 or not any(c in str(exc) for c in ("429", "503")):
                raise
            time.sleep(5 * 2 ** attempt)  # 5, 10, 20 s
    seconds = time.perf_counter() - start

    usage = getattr(response, "usage_metadata", None)
    record = {
        "model": MODEL,
        "system": system,
        "input": user,
        "output": response.text,
        "tokens_in": getattr(usage, "prompt_token_count", None),   # None = unknown, never 0
        "tokens_out": getattr(usage, "candidates_token_count", None),
        "seconds": round(seconds, 2),
        "from_cache": False,
    }
    cache_file.write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8")
    return record


# ---------------------------------------------------------------------------
# Matching LLM-named places to the database
# ---------------------------------------------------------------------------
def _norm(text: str) -> str:
    nfkd = unicodedata.normalize("NFKD", str(text).lower())
    return " ".join("".join(c for c in nfkd if not unicodedata.combining(c)).split())


def match_place(name: str, places: pd.DataFrame, center: str | None) -> str | None:
    """Return the id of the database place with this name, or None if not found.

    Exact normalised name first, then containment either way (e.g. "Mucem" inside
    "Mucem - Musee des civilisations..."; names of 5+ characters only), then a close
    fuzzy match (cutoff 0.85). Lenient on purpose, so B1 is not penalised for naming
    variants. Several matches: the one nearest to the center.
    """
    target = _norm(name)
    candidates = places[places["name_norm"] == target]
    if candidates.empty and len(target) >= 5:
        contains = places["name_norm"].map(lambda n: len(n) >= 5 and (target in n or n in target))
        candidates = places[contains]
    if candidates.empty:
        close = difflib.get_close_matches(target, places["name_norm"].unique(), n=1, cutoff=0.85)
        if not close:
            return None
        candidates = places[places["name_norm"] == close[0]]
    if len(candidates) > 1 and center in LANDMARKS:
        lat, lon = LANDMARKS[center]
        dist = (candidates["lat"] - lat) ** 2 + (candidates["lon"] - lon) ** 2
        candidates = candidates.loc[[dist.idxmin()]]
    return str(candidates.iloc[0]["id"])


def load_places() -> pd.DataFrame:
    places = pd.read_csv(PLACES_CSV, dtype={"postcode": str})
    places["name_norm"] = places["name"].map(_norm)
    return places


# ---------------------------------------------------------------------------
# B1
# ---------------------------------------------------------------------------
def run_b1(test: dict, places: pd.DataFrame) -> dict:
    """Run baseline B1 on one test request and return its result record."""
    call = _call_gemini(B1_SYSTEM, test["request"], B1_SCHEMA, cache_key=f"b1_{test['id']}")
    answer = json.loads(call["output"])
    named = answer.get("places", [])

    gold = test["expected_constraints"]
    center = gold["center"] if gold else None
    matched, not_in_db = [], []
    for p in named:
        pid = match_place(p["name"], places, center)
        (matched.append(pid) if pid else not_in_db.append(p["name"]))

    # Same independent check as the agent, against the GOLD constraints of the test set.
    violations = [f"{n}: not found in the Acceslibre data (invented or unverifiable)" for n in not_in_db]
    if gold and matched:
        violations += check_plan(gold, matched)

    status = "completed" if named else "no_safe_match"
    result = {
        "id": test["id"],
        "system": "b1",
        "status": status,
        "outcome_matches_expected": status in test["expected_status"],
        "n_places": len(named),
        "n_not_in_db": len(not_in_db),
        "place_ids": matched,
        "violations": violations,
        "passes_check": bool(named) and not violations,
        # Correct = right final status AND, if places were recommended, every one passes.
        "correct": status in test["expected_status"] and (status != "completed" or (bool(named) and not violations)),
        "answer": answer,
        "tokens_in": call["tokens_in"],
        "tokens_out": call["tokens_out"],
        "seconds": call["seconds"],
        "wait_seconds": 0.0,  # B1 never asks the user
        "from_cache": call["from_cache"],
    }
    trace = [{"step": 1, "action": "llm_recommend", **{k: call[k] for k in
              ("model", "system", "input", "output", "tokens_in", "tokens_out", "seconds")}},
             {"step": 2, "action": "check_plan (gold constraints)",
              "input": {"place_ids": matched, "not_in_db": not_in_db},
              "output": violations, "tokens_in": 0, "tokens_out": 0, "seconds": 0.0}]
    TRACES_DIR.mkdir(parents=True, exist_ok=True)
    (TRACES_DIR / f"{test['id']}_b1.json").write_text(
        json.dumps({"result": result, "trace": trace}, ensure_ascii=False, indent=2), encoding="utf-8")
    return result


def load_tests(ids: list[str] | None = None) -> list[dict]:
    tests = json.loads(TEST_REQUESTS.read_text(encoding="utf-8"))["requests"]
    return [t for t in tests if not ids or t["id"] in ids]


if __name__ == "__main__":
    places = load_places()
    results = []
    for test in load_tests(sys.argv[1:]):
        r = run_b1(test, places)
        results.append(r)
        print(f"{r['id']} {r['status']:<14} places={r['n_places']} not_in_db={r['n_not_in_db']} "
              f"passes={r['passes_check']} correct={r['correct']} "
              f"tokens={r['tokens_in']}/{r['tokens_out']} {r['seconds']}s")
        for v in r["violations"]:
            print("   -", v)
    if results:
        n = len(results)
        print(f"\nB1 correct: {sum(r['correct'] for r in results)}/{n} | "
              f"places not in data: {sum(r['n_not_in_db'] for r in results)}/"
              f"{sum(r['n_places'] for r in results)} named")
