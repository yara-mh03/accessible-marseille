# Accessible Marseille

An outing planner for wheelchair users in Marseille. A free-text request goes in
("a café and a museum near the Vieux-Port with a step-free entrance and adapted
toilets, under 1 km"); a short plan comes out in which every place is verified
accessible in the Acceslibre open data and the walk fits the distance budget.

Hackathon project for *Large Language Models in Data Science* (AMU, 4 December 2026).

## Team

| Name | Role |
| --- | --- |
| TODO | Data & tools |
| TODO | Agent loop |
| TODO | Evaluation & presentation |

## How it works

TODO: loop diagram and short description (request → parse → search → select → check → revise / stop).

## Installation

```sh
python -m venv .venv
# Windows: .\.venv\Scripts\Activate.ps1   |   macOS/Linux: source .venv/bin/activate
python -m pip install -r requirements.txt
```

Create a `.env` file at the repository root (never commit it):

```
GEMINI_API_KEY=your_key_here
```

## Data

Download `acceslibre.csv` from
[data.gouv.fr](https://www.data.gouv.fr/datasets/accessibilite-des-etablissements-recevant-du-public-erp-pour-les-personnes-en-situation-de-handicap)
(Licence Ouverte 2.0) into `data/raw/`, then run:

```sh
python -m src.data
```

This produces `data/marseille_places.csv` (already committed, so this step is optional).

## How to run

TODO: open `notebooks/demo.ipynb` and run all cells from a fresh kernel.

## Results

TODO: baseline comparison table and link to traces in `reports/`.

## Limitations

- Acceslibre data is crowd-sourced and not verified before upload: we check what the database says, not what is true on the street.
- Walking distance is straight-line (haversine), not a real route.
