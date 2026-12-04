"""
baselines.py — Person C
Baselines compared with the agent on the same 12 test requests (data/test_requests.json).

B1  LLM only: Gemini recommends places from its own knowledge, with no tools and no data.
    The places it names are then looked up in marseille_places.csv and checked with the
    same independent check_plan as the agent (using the gold constraints of the test set).
    Question it answers: are tools and checks needed at all?

B2  No LLM: keyword parsing of the request + pandas filter on the data. Picks the nearest
    place per requested category whose needs are all True. Cannot ask for clarification
    and never widens the radius.
    Question it answers: what does the LLM add?

Run from the repo root:
    python -m src.baselines              # B1 and B2 on all 12 requests
    python -m src.baselines b2           # only B2
    python -m src.baselines b1 R01 R07   # one system, selected requests
"""

import difflib
import json
import math
import os
import re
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


# Second held-out set (R13-R20), written by a teammate who never saw B2's keyword lists.
PARAPHRASES = ROOT / "data" / "test_paraphrases.json"


def load_tests(ids: list[str] | None = None) -> list[dict]:
    """Main test set (R01-R12) plus the paraphrase set (R13-R20) if it exists."""
    tests = json.loads(TEST_REQUESTS.read_text(encoding="utf-8"))["requests"]
    if PARAPHRASES.exists():
        tests += json.loads(PARAPHRASES.read_text(encoding="utf-8"))["requests"]
    return [t for t in tests if not ids or t["id"] in ids]


# ---------------------------------------------------------------------------
# B2: keywords + pandas, no LLM
# ---------------------------------------------------------------------------
CATEGORY_KEYWORDS = {
    "cafe": ["cafe", "bar", "brasserie", "coffee"],
    "restaurant": ["restaurant", "manger", "dejeuner", "diner", "eat"],
    "musee": ["musee", "museum"],
    "bibliotheque": ["bibliotheque", "mediatheque", "library"],
    "pharmacie": ["pharmacie", "pharmacy"],
}
# Category -> exact Acceslibre activity labels in marseille_places.csv
CATEGORY_ACTIVITIES = {
    "cafe": ["cafe, bar, brasserie"],
    "restaurant": ["restaurant", "hotel restaurant"],
    "musee": ["musee"],
    "bibliotheque": ["bibliotheque mediatheque"],
    "pharmacie": ["pharmacie"],
}
LANDMARK_KEYWORDS = {
    "Vieux-Port": ["vieux-port", "vieux port", "old port"],
    "Saint-Charles": ["saint-charles", "saint charles", "st charles", "st-charles"],
    "Castellane": ["castellane"],
    "Joliette": ["joliette"],
    "Notre-Dame-de-la-Garde": ["notre-dame", "notre dame", "bonne mere"],
    "Prado": ["prado"],
}
NEED_KEYWORDS = {
    "step_free_entrance": ["fauteuil", "wheelchair", "plain-pied", "sans marche",
                           "step-free", "step free", "accessible"],
    "adapted_toilets": ["toilette", "sanitaire", "wc", "toilet"],
    "staff_trained": ["malvoyant", "deficient", "personnel forme", "visually"],
}


def parse_keywords(request: str) -> dict:
    """Rule-based parse of a request into the constraints JSON (no LLM)."""
    text = _norm(request)
    words = set(re.findall(r"[a-z]+", text))

    def has(kw: str) -> bool:
        if " " in kw or "-" in kw:
            return kw in text
        return any(w == kw or w == kw + "s" or w == kw + "x" for w in words)  # plurals

    categories = [c for c, kws in CATEGORY_KEYWORDS.items() if any(has(k) for k in kws)]
    centers = [n for n, kws in LANDMARK_KEYWORDS.items() if any(k in text for k in kws)]
    needs = [n for n, kws in NEED_KEYWORDS.items() if any(k in text for k in kws)]
    max_km = 1.0
    m = re.search(r"(\d+(?:[.,]\d+)?)\s*(km|m)\b", text)
    if m:
        value = float(m.group(1).replace(",", "."))
        max_km = value if m.group(2) == "km" else value / 1000
    return {
        "categories": categories,
        "center": centers[0] if centers else None,   # naive: first landmark mentioned
        "max_km": max_km,
        "needs": needs,
        "need_type": "visual" if "staff_trained" in needs else "mobility",
    }


def constraints_match(parsed: dict | None, gold: dict | None) -> bool | None:
    """Parse accuracy: same categories, center, distance and needs as the gold constraints."""
    if gold is None or parsed is None:
        return None
    return (set(parsed.get("categories", [])) == set(gold["categories"])
            and parsed.get("center") == gold["center"]
            and abs(float(parsed.get("max_km", 0)) - gold["max_km"]) < 1e-6
            and set(parsed.get("needs", [])) == set(gold["needs"]))


def _km(lat1, lon1, lat2, lon2) -> float:
    p1, p2 = math.radians(lat1), math.radians(lat2)
    a = (math.sin((p2 - p1) / 2) ** 2
         + math.cos(p1) * math.cos(p2) * math.sin(math.radians(lon2 - lon1) / 2) ** 2)
    return 2 * 6371.0 * math.asin(math.sqrt(a))


def run_b2(test: dict, places: pd.DataFrame) -> dict:
    """Run baseline B2 on one test request and return its result record."""
    start = time.perf_counter()
    parsed = parse_keywords(test["request"])

    place_ids, reason = [], ""
    if not parsed["categories"] or parsed["center"] is None:
        reason = "could not identify a place type and a Marseille starting point"
    else:
        lat, lon = LANDMARKS[parsed["center"]]
        for cat in parsed["categories"]:
            cand = places[places["activity"].isin(CATEGORY_ACTIVITIES[cat])].copy()
            for need in parsed["needs"]:
                cand = cand[cand[need].astype(str) == "True"]   # unknown / False excluded
            cand["km"] = [_km(lat, lon, a, b) for a, b in zip(cand["lat"], cand["lon"])]
            cand = cand[cand["km"] <= parsed["max_km"]].sort_values("km")
            if cand.empty:
                place_ids, reason = [], f"no verified {cat} within {parsed['max_km']} km"
                break
            place_ids.append(str(cand.iloc[0]["id"]))
    seconds = time.perf_counter() - start

    gold = test["expected_constraints"]
    violations = check_plan(gold, place_ids) if gold and place_ids else []
    status = "completed" if place_ids else "no_safe_match"
    result = {
        "id": test["id"],
        "system": "b2",
        "status": status,
        "outcome_matches_expected": status in test["expected_status"],
        "parsed_constraints": parsed,
        "parse_correct": constraints_match(parsed, gold),
        "n_places": len(place_ids),
        "n_not_in_db": 0,
        "place_ids": place_ids,
        "violations": violations,
        "passes_check": bool(place_ids) and not violations,
        "correct": status in test["expected_status"] and (status != "completed" or (bool(place_ids) and not violations)),
        "answer": reason or "places found",
        "tokens_in": 0,     # no model call: genuinely zero, not unknown
        "tokens_out": 0,
        "seconds": round(seconds, 3),
        "wait_seconds": 0.0,  # B2 cannot ask the user
        "from_cache": False,
    }
    trace = [{"step": 1, "action": "keyword_parse", "input": test["request"], "output": parsed,
              "tokens_in": 0, "tokens_out": 0, "seconds": None},
             {"step": 2, "action": "pandas_filter", "input": parsed,
              "output": {"place_ids": place_ids, "reason": reason},
              "tokens_in": 0, "tokens_out": 0, "seconds": round(seconds, 3)},
             {"step": 3, "action": "check_plan (gold constraints)", "input": place_ids,
              "output": violations, "tokens_in": 0, "tokens_out": 0, "seconds": 0.0}]
    TRACES_DIR.mkdir(parents=True, exist_ok=True)
    (TRACES_DIR / f"{test['id']}_b2.json").write_text(
        json.dumps({"result": result, "trace": trace}, ensure_ascii=False, indent=2), encoding="utf-8")
    return result


RUNNERS = {"b1": run_b1, "b2": run_b2}


if __name__ == "__main__":
    args = sys.argv[1:]
    systems = [a for a in args if a in RUNNERS] or list(RUNNERS)
    ids = [a for a in args if a not in RUNNERS]
    places = load_places()
    for system in systems:
        print(f"\n=== {system.upper()} ===")
        results = []
        for test in load_tests(ids):
            r = RUNNERS[system](test, places)
            results.append(r)
            extra = f" parse_ok={r['parse_correct']}" if "parse_correct" in r else f" not_in_db={r['n_not_in_db']}"
            print(f"{r['id']} {r['status']:<14} places={r['n_places']}{extra} "
                  f"passes={r['passes_check']} correct={r['correct']} "
                  f"tokens={r['tokens_in']}/{r['tokens_out']} {r['seconds']}s")
            for v in r["violations"]:
                print("   -", v)
        if results:
            line = f"{system.upper()} correct: {sum(r['correct'] for r in results)}/{len(results)}"
            if system == "b1":
                line += (f" | places not in data: {sum(r['n_not_in_db'] for r in results)}/"
                         f"{sum(r['n_places'] for r in results)} named")
            else:
                parsed = [r["parse_correct"] for r in results if r["parse_correct"] is not None]
                line += f" | parse correct: {sum(parsed)}/{len(parsed)}"
            print(line)
