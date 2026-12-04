"""
tools.py — Person A (Aylin)
Tools called by the agent loop (Person B).

- search_places : find candidate places matching constraints
                  (sentence-transformers embeddings for category matching, W2)
- route_km      : haversine walk distance along a route (straight-line, W1)
"""

import math
import unicodedata
from functools import lru_cache

import numpy as np
import pandas as pd

from src.contract import LANDMARKS, PLACES_CSV

_MODEL_NAME = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
_model = None
_df: pd.DataFrame | None = None
_activity_embeddings: dict[str, np.ndarray] = {}
_SIMILARITY_THRESHOLD = 0.45


def _get_model():
    global _model
    if _model is None:
        from sentence_transformers import SentenceTransformer
        _model = SentenceTransformer(_MODEL_NAME)
    return _model


def _embed(texts: list[str]) -> np.ndarray:
    model = _get_model()
    embs = model.encode(texts, convert_to_numpy=True, show_progress_bar=False)
    norms = np.linalg.norm(embs, axis=1, keepdims=True)
    norms = np.where(norms == 0, 1.0, norms)
    return embs / norms


def _load_places() -> pd.DataFrame:
    global _df, _activity_embeddings
    if _df is None:
        if not PLACES_CSV.exists():
            raise FileNotFoundError(
                f"Places file not found at {PLACES_CSV}. "
                "Run python -m src.data first."
            )
        _df = pd.read_csv(PLACES_CSV, dtype={"postcode": str})
        for col in ["step_free_entrance", "adapted_toilets",
                    "adapted_parking", "staff_trained"]:
            _df[col] = _df[col].map(
                lambda v: True if str(v) == "True"
                else (False if str(v) == "False" else None)
                if pd.notna(v) else None
            )
        # Cache embeddings for all unique activities at load time
        unique_activities = _df["activity"].dropna().unique().tolist()
        embs = _embed(unique_activities)
        _activity_embeddings = {act: embs[i] for i, act in enumerate(unique_activities)}
    return _df


def _haversine(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    R = 6371.0
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)
    a = (math.sin(dphi / 2) ** 2
         + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2) ** 2)
    return R * 2 * math.asin(math.sqrt(a))


def _normalise(text: str) -> str:
    nfkd = unicodedata.normalize("NFKD", text.lower())
    return "".join(c for c in nfkd if not unicodedata.combining(c))


@lru_cache(maxsize=256)
def _category_embedding(category: str) -> np.ndarray:
    return _embed([category])[0]


def _matches_category(activity: str, category: str) -> bool:
    act_norm = _normalise(str(activity))
    cat_norm = _normalise(str(category))
    if cat_norm in act_norm or act_norm in cat_norm:
        return True
    try:
        emb_act = _activity_embeddings.get(str(activity))
        if emb_act is None:
            emb_act = _embed([str(activity)])[0]
        emb_cat = _category_embedding(category)
        return float(np.dot(emb_act, emb_cat)) >= _SIMILARITY_THRESHOLD
    except Exception:
        return False


def search_places(constraints: dict, k: int = 15) -> list[dict]:
    """Return up to k candidates per category, merged and sorted by distance.

    For each category separately: return the k nearest places (unknowns included).
    Also always include any place within max_km whose accessibility needs are all True,
    even if it would be ranked beyond k — so a valid place is never missed.
    Results are merged, deduplicated, and sorted by distance.
    """
    categories = constraints.get("categories", [])
    center_name = constraints.get("center", "Vieux-Port")
    max_km = float(constraints.get("max_km", 1.0))
    needs = constraints.get("needs", [])

    if center_name not in LANDMARKS:
        raise ValueError(
            f"Unknown landmark '{center_name}'. "
            f"Choose from: {list(LANDMARKS.keys())}"
        )

    center_lat, center_lon = LANDMARKS[center_name]
    df = _load_places()

    df = df.copy()
    df["distance_km"] = df.apply(
        lambda row: _haversine(center_lat, center_lon, row["lat"], row["lon"]),
        axis=1,
    )

    collected: dict[str, dict] = {}

    cats = categories if categories else [None]
    for cat in cats:
        if cat is not None:
            mask = df["activity"].apply(
                lambda act: _matches_category(str(act), cat)
            )
            subset = df[mask]
        else:
            subset = df

        # Top k nearest (unknowns included)
        top_k = (
            subset[subset["distance_km"] <= max_km]
            .sort_values("distance_km")
            .head(k)
        )
        for rec in top_k.to_dict(orient="records"):
            collected[rec["id"]] = rec

        # Always include verified places within max_km even beyond rank k
        if needs:
            def all_needs_true(row):
                return all(row.get(n) is True for n in needs)
            verified = subset[
                (subset["distance_km"] <= max_km) &
                subset.apply(all_needs_true, axis=1)
            ]
            for rec in verified.to_dict(orient="records"):
                collected[rec["id"]] = rec

    result = sorted(collected.values(), key=lambda r: r["distance_km"])
    return result


def route_km(center: str, place_ids: list[str]) -> float:
    """Haversine walk distance (km): center → p1 → p2 → ...

    Straight-line approximation — stated as a limitation in the README.
    """
    if center not in LANDMARKS:
        raise ValueError(
            f"Unknown landmark '{center}'. "
            f"Choose from: {list(LANDMARKS.keys())}"
        )

    df = _load_places().set_index("id")
    waypoints: list[tuple[float, float]] = [LANDMARKS[center]]
    for pid in place_ids:
        if pid not in df.index:
            raise ValueError(f"Place id '{pid}' not found in {PLACES_CSV.name}.")
        row = df.loc[pid]
        waypoints.append((float(row["lat"]), float(row["lon"])))

    total = 0.0
    for i in range(len(waypoints) - 1):
        total += _haversine(*waypoints[i], *waypoints[i + 1])
    return round(total, 4)