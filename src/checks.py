"""
checks.py — Person A (Aylin)
Independent pandas check — no LLM involved (Week 3: independent checks).

check_plan(constraints, place_ids) -> list[str]
    [] = plan passes every constraint
    non-empty = one readable violation message per problem
"""

import unicodedata

import pandas as pd

from src.contract import CATEGORY_ACTIVITIES, PLACES_CSV
from src.tools import route_km

NEED_TO_COLUMN: dict[str, str] = {
    "step_free_entrance": "step_free_entrance",
    "adapted_toilets":    "adapted_toilets",
    "adapted_parking":    "adapted_parking",
    "staff_trained":      "staff_trained",
}


def check_plan(constraints: dict, place_ids: list[str]) -> list[str]:
    """Pure-pandas verification of a proposed plan. No LLM, no embedding model.

    Checks:
      1. Every place_id exists in marseille_places.csv.
      2. Category check: deterministic lookup via CATEGORY_ACTIVITIES dict.
      3. Every required need column is True (not False, not None/unknown).
      4. Total haversine route distance <= constraints["max_km"].

    Args:
        constraints: same dict the agent used to call search_places.
        place_ids: list of place id strings the LLM selected.

    Returns:
        [] if the plan passes all checks.
        Otherwise a list of human-readable violation strings.
    """
    if not place_ids:
        return ["no places selected"]

    df = pd.read_csv(PLACES_CSV, dtype={"postcode": str})
    for col in ["step_free_entrance", "adapted_toilets",
                "adapted_parking", "staff_trained"]:
        df[col] = df[col].map(
            lambda v: True if str(v) == "True"
            else (False if str(v) == "False" else None)
            if pd.notna(v) else None
        )
    df = df.set_index("id")

    needs: list[str] = constraints.get("needs", [])
    categories: list[str] = constraints.get("categories", [])
    max_km: float = float(constraints.get("max_km", 1.0))
    center: str = constraints.get("center", "Vieux-Port")

    violations: list[str] = []

    for pid in place_ids:
        if pid not in df.index:
            violations.append(f"Place {pid} does not exist")
            continue

        row = df.loc[pid]
        name = str(row.get("name", pid))

        # Category check — deterministic: CATEGORY_ACTIVITIES dict, no model
        if categories:
            activity = str(row.get("activity", "")).lower()
            matched = False
            for cat in categories:
                allowed = CATEGORY_ACTIVITIES.get(cat, [])
                if not allowed:
                    # Category not in mapping — substring fallback only
                    cat_norm = unicodedata.normalize("NFKD", cat.lower())
                    cat_norm = "".join(c for c in cat_norm if not unicodedata.combining(c))
                    act_norm = unicodedata.normalize("NFKD", activity)
                    act_norm = "".join(c for c in act_norm if not unicodedata.combining(c))
                    if cat_norm in act_norm or act_norm in cat_norm:
                        matched = True
                        break
                elif activity in allowed:
                    matched = True
                    break
            if not matched:
                violations.append(
                    f"{name} ({pid}): activity '{row.get('activity')}' does not match {categories}"
                )

        # Accessibility needs check
        for need in needs:
            col = NEED_TO_COLUMN.get(need)
            if col is None:
                continue
            value = row[col]
            if value is True:
                pass
            elif value is False:
                violations.append(f"{name} ({pid}): {col} = False")
            else:
                violations.append(f"{name} ({pid}): {col} = unknown")

    # Route distance check
    existing_ids = [pid for pid in place_ids if pid in df.index]
    if existing_ids:
        try:
            total_km = route_km(center, existing_ids)
            if total_km > max_km:
                violations.append(
                    f"route {total_km:.1f} km > {max_km:.1f} km budget"
                )
        except ValueError as exc:
            violations.append(f"route error: {exc}")

    return violations