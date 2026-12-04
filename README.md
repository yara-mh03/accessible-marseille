# Accessible Marseille

**An outing planner for wheelchair users in Marseille.** A free-text request goes in
("un café et un musée près du Vieux-Port, avec entrée de plain-pied et toilettes adaptées,
à moins de 1 km"); a short plan comes out in which **every place is verified accessible in
the Acceslibre open data** and the walk fits the distance budget. If no place can be
verified, it says so instead of guessing.

Hackathon project, *Large Language Models in Data Science* (Aix-Marseille Université,
4 December 2026).

## Team

| Name | Role |
| --- | --- |
| Aylin Bengu | Data & tools: data pipeline, search and distance tools, independent check, map |
| Rolly Rhania Kezamutima | Agent loop: Gemini client, prompts, loop, traces |
| Yara Hamze | Evaluation & presentation: test sets, baselines, evaluation, W4 comparison, demo, report |

## How it works

```text
request ─► Parse (LLM, constraints JSON) ─► start point & needs known? ──no──► ask the user, wait for reply
                                                   │ yes
                                                   ▼
                            Search tools (Python): search_places + route_km   (no verified place? search wider, keep the user's limit)
                                                   ▼
                            Select places (LLM): picks IDs among the candidates
                                                   ▼
                            check_plan (pandas, no LLM): every need True? category ok? route ≤ budget?
                               │ no: violations fed back → revise (max 4 attempts)
                               ▼ yes
                            answer + map (completed)   |   stop: no_safe_match / attempt_limit
```

- **The model only parses and chooses.** It never names places from memory: every place
  comes from `data/marseille_places.csv` through `search_places`.
- **Unknown = not verified.** A place whose accessibility field is empty fails the check.
- **The check is independent of the model:** plain pandas on the raw data.

## Installation

```sh
python -m venv .venv
# Windows: .\.venv\Scripts\Activate.ps1   |   macOS/Linux: source .venv/bin/activate
python -m pip install -r requirements.txt
```

Create a `.env` file at the repository root (never committed) with a free Gemini key from
[Google AI Studio](https://aistudio.google.com/apikey):

```
GEMINI_API_KEY=your_key_here
```

## Data

- `data/marseille_places.csv` (committed): 5,207 public places in Marseille (postcodes
  13001–13016) with standardised accessibility fields.
- Source: the national Acceslibre database,
  [data.gouv.fr](https://www.data.gouv.fr/datasets/accessibilite-des-etablissements-recevant-du-public-erp-pour-les-personnes-en-situation-de-handicap),
  Licence Ouverte 2.0. To rebuild the Marseille file, download `acceslibre.csv` into
  `data/raw/` and run `python -m src.data`.
- Test sets: `data/test_requests.json` (R01–R12) and `data/test_paraphrases.json`
  (R13–R20), with expected outcomes committed before any system was run.
  `data/classify_requests.csv`: 30 labelled requests for the need-type comparison.

## How to run

| What | Command |
| --- | --- |
| **Interactive app** | `streamlit run app.py` → opens http://localhost:8501 |
| Demo and results notebook (entry point) | open `notebooks/demo.ipynb`, run all cells from a fresh kernel |
| Baselines B1 + B2 | `python -m src.baselines` |
| Agent on all test requests | `python -m src.eval run-agent` |
| Results table | `python -m src.eval` → `reports/results.md` |
| Need-type comparison (W4) | `python -m src.classify` → `reports/classify_results.md` |

Model calls are cached in `reports/cache/` (git-ignored), so re-running costs nothing.

**The app** (`app.py`): type a request in French or English (or pick one of three examples) and get the verified
places, a map (green = verified) and the agent's trace. If the request has no starting point, the agent asks the
question on the page and waits for your answer before continuing.

## Models

- **Gemini 3.5 Flash-Lite** (free tier, the course model): request parsing and place
  selection, with structured JSON output.
- **sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2** (local): matching
  categories to Acceslibre activity labels.
- **MoritzLaurer/multilingual-MiniLMv2-L6-mnli-xnli**, revision `0a71e92a…` (local):
  zero-shot baseline in the need-type comparison.

## Code

| Module | Purpose |
| --- | --- |
| `src/contract.py` | Shared names: paths, landmarks, categories, signatures |
| `src/data.py` | Filters the national CSV to Marseille and standardises columns |
| `src/tools.py` | `search_places` (per-category candidates) and `route_km` (haversine) |
| `src/checks.py` | `check_plan`: independent pandas check, returns violation messages |
| `src/map.py` | Folium map: green = passed, red = failed |
| `src/llm.py`, `src/prompts.py`, `src/loop.py` | Gemini client, prompts, the agent loop `run_agent` |
| `src/baselines.py` | B1 (LLM only) and B2 (keywords + pandas, no LLM) |
| `src/eval.py` | Runs the agent and builds the comparison table |
| `src/classify.py` | Need-type classification: keywords vs zero-shot vs LLM |
| `app.py` | Streamlit interface over `run_agent`: request, clarification on the page, answer, map, trace |

## Results

Same 20 held-out requests for every system. *Correct* = expected final status **and**
every recommended place passes `check_plan` against the gold constraints.

| System | R01–R12 | R13–R20 (paraphrases) | Total |
| --- | --- | --- | --- |
| B1: LLM only, no tools | 3/12 | 0/8 | 3/20 |
| B2: keywords + pandas, no LLM | 10/12 | 3/8 | 13/20 |
| **Agent** | **11/12** | **8/8** | **19/20** |

- B1: 11 of the 19 places it named (8/11 on R01–R12, 3/8 on R13–R20) are not in the Acceslibre data
  (unverifiable); the others exist but fail a check (too far, or a required field unknown).
- B2: strong on requests phrased with its keywords, breaks on ordinary wording
  ("la gare", "resto", "boire un verre") and cannot ask for clarification.
- Agent: 14/14 recommended plans pass the independent check; 16/17 requests parsed exactly as
  the gold constraints; 5 clarifications asked; about 2 model calls and 2,800 tokens per request
  (USD 0.024 for all 20); 13.9 s per request including a deliberate 4.5 s pause between calls for
  the free tier. Its one failure is R11 (contradictory request): it asked which starting point to use
  and, given the scripted reply "Saint-Charles", returned a café; our test file expected
  `no_safe_match` but also scripted that reply, so the expectation itself was inconsistent.
- Failures found and fixed during evaluation: (1) the selection prompt dumped about 85 raw
  candidates (about 20,000 characters) and the model answered "no museum" although verified ones
  were listed (`reports/traces/test_revision_agent.json`: 4 empty selections, `attempt_limit`);
  a compact candidate list grouped by category fixed it. (2) Requests without a distance were
  rejected instead of using the 1 km default (`reports/traces/bugfix_R03_before.json`); fixed, and
  all agent runs repeated.
- Need-type classification on 15 test requests: keywords 0.53, zero-shot 0.40, LLM 1.00.

Full tables: `reports/results.md`, `reports/classify_results.md`. Traces: `reports/traces/`.

## Limitations

- **Acceslibre is crowd-sourced and not verified before upload:** we check what the
  database says, not what is true on the street.
- Walking distance is straight-line (haversine), not a real route.
- `staff_trained` (visual/hearing support) is empty for every Marseille place, so the
  system can only answer "no safe match" for those needs.
- Small test sets (20 + 15 requests); written by team members (the paraphrase set without
  looking at the baseline's keyword lists, but still not fully independent).
- Clarification replies in automated evaluation are simulated (scripted); the live demo
  waits for a real reply.
- In the final run every completed plan passed the check at the first attempt, so the in-loop
  revision path is shown by the pre-fix trace rather than by the final evaluation.
- The category mapping counts fast food as "restaurant" and bar-tabac / tea rooms as "café".
