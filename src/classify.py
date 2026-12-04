"""
classify.py — Person C
Week 4 comparison: which method best detects the TYPE of accessibility need in a request
(mobility / visual / hearing)? In the product this routes the request: a visual or
hearing need maps to `staff_trained`, a mobility need to entrance / toilets / parking.

Methods, as in the Week 4 lab:
  1. keywords  : hand-written rules (written from the DEV split only)
  2. zero-shot : pretrained multilingual NLI model from Hugging Face, no training
  3. llm       : Gemini with a fixed label set (structured output), test split only

Data: data/classify_requests.csv (30 requests, 10 per label; dev = 15, test = 15).
The test split is used once, after every setting is frozen.

Run from the repo root:
    python -m src.classify
"""

import json
import re
import time
import unicodedata

import pandas as pd

from src.baselines import _call_gemini
from src.contract import DATA_DIR, ROOT

LABELS = ["mobility", "visual", "hearing"]
DATA = DATA_DIR / "classify_requests.csv"
REPORTS = ROOT / "reports"

# --- 2. zero-shot model (Week 2: pin the exact revision) ---------------------------
ZS_MODEL = "MoritzLaurer/multilingual-MiniLMv2-L6-mnli-xnli"
ZS_REVISION = "0a71e92a985b6e1ad1828cf67ce9c459639c1dca"  # TODO: paste the hash printed on the first run, so results are reproducible
ZS_LABELS = {  # natural-language descriptions used as NLI hypotheses
    "mobility": "un handicap moteur ou des difficultés à marcher",
    "visual": "un handicap visuel",
    "hearing": "un handicap auditif",
}
ZS_TEMPLATE = "Cette personne a {}."

# --- 1. keyword rules (written from the dev split only) ----------------------------
KEYWORDS = {
    "visual": ["aveugle", "chien guide", "malvoyant", "braille", "visually", "audio description",
               "vue", "non-voyant", "blind"],
    "hearing": ["sourd", "deaf", "langue des signes", "sign language", "malentendant",
                "boucle magnetique", "entend", "lsf", "sous-titre"],
    "mobility": ["fauteuil", "wheelchair", "marcher", "marche", "step", "bequille", "pmr", "rampe"],
}
DEFAULT_LABEL = "mobility"  # most common need in our use case

# --- 3. LLM ----------------------------------------------------------------------
LLM_SYSTEM = (
    "Classify the accessibility need expressed in the request into exactly one label: "
    "mobility (difficulty walking, wheelchair, stairs), visual (blindness, low vision) "
    "or hearing (deafness, hard of hearing)."
)
LLM_SCHEMA = {"type": "object",
              "properties": {"label": {"type": "string", "enum": LABELS}},
              "required": ["label"]}


def _norm(text: str) -> str:
    nfkd = unicodedata.normalize("NFKD", text.lower())
    return "".join(c for c in nfkd if not unicodedata.combining(c))


def classify_keywords(text: str) -> str:
    t = _norm(text)
    for label in ["visual", "hearing", "mobility"]:
        if any(re.search(r"\b" + re.escape(k), t) for k in KEYWORDS[label]):
            return label
    return DEFAULT_LABEL


def make_zero_shot():
    from transformers import pipeline
    clf = pipeline("zero-shot-classification", model=ZS_MODEL, revision=ZS_REVISION)
    revision = ZS_REVISION
    if revision is None:
        try:
            from huggingface_hub import model_info
            revision = model_info(ZS_MODEL).sha
        except Exception:
            revision = "unknown (pin it by hand)"
    print(f"Zero-shot model {ZS_MODEL} revision: {revision}")
    hyps = list(ZS_LABELS.values())

    def classify(text: str) -> str:
        out = clf(text, candidate_labels=hyps, hypothesis_template=ZS_TEMPLATE)
        return next(k for k, v in ZS_LABELS.items() if v == out["labels"][0])
    return classify


def classify_llm(row) -> tuple[str, dict]:
    call = _call_gemini(LLM_SYSTEM, row.text, LLM_SCHEMA, cache_key=f"cls_{row.id}")
    if not call["from_cache"]:
        time.sleep(4.5)  # stay under the free-tier limit of about 15 requests per minute
    return json.loads(call["output"])["label"], call


def main() -> None:
    df = pd.read_csv(DATA)
    rows = []

    methods = {"keywords": classify_keywords}
    try:
        methods["zero-shot"] = make_zero_shot()
    except Exception as exc:  # e.g. no internet for the first download
        print(f"Zero-shot skipped: {exc}")

    for name, fn in methods.items():
        for row in df.itertuples():
            start = time.perf_counter()
            pred = fn(row.text)
            rows.append({"method": name, "id": row.id, "split": row.split, "label": row.label,
                         "pred": pred, "seconds": time.perf_counter() - start,
                         "tokens_in": 0, "tokens_out": 0})

    for row in df[df["split"] == "test"].itertuples():  # LLM: test only (no tuning needed)
        pred, call = classify_llm(row)
        rows.append({"method": "llm", "id": row.id, "split": row.split, "label": row.label,
                     "pred": pred, "seconds": call["seconds"],
                     "tokens_in": call["tokens_in"], "tokens_out": call["tokens_out"]})

    res = pd.DataFrame(rows)
    res["correct"] = res["label"] == res["pred"]
    summary = (res.groupby(["split", "method"], sort=False)
                  .agg(accuracy=("correct", "mean"), n=("correct", "size"),
                       seconds_per_request=("seconds", "mean"),
                       tokens_in=("tokens_in", lambda s: None if s.isna().any() else s.sum()),
                       tokens_out=("tokens_out", lambda s: None if s.isna().any() else s.sum()))
                  .round(3).reset_index())
    errors = res[(res["split"] == "test") & ~res["correct"]][["method", "id", "label", "pred"]]
    errors = errors.merge(df[["id", "text"]], on="id")

    REPORTS.mkdir(exist_ok=True)
    res.to_csv(REPORTS / "classify_per_request.csv", index=False)
    md = ["# Need-type classification (Week 4 comparison)", "",
          "30 requests (10 per label). Keyword rules were written from the dev split only; "
          "the test split was run once, with every setting frozen. LLM run on test only.", "",
          summary.to_markdown(index=False), "", "## Test errors", "",
          errors.to_markdown(index=False) if len(errors) else "None."]
    (REPORTS / "classify_results.md").write_text("\n".join(md), encoding="utf-8")
    print(summary.to_string(index=False))
    print("\nTest errors:\n" + (errors.to_string(index=False) if len(errors) else "none"))
    print("\nSaved reports/classify_results.md and reports/classify_per_request.csv")


if __name__ == "__main__":
    main()
