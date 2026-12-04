"""
checks.py — Person A (Aylin)
Independent pandas check — no LLM involved (Week 3: independent checks).

check_plan(constraints, place_ids) -> list[str]
    [] = plan passes every constraint
    non-empty = one readable violation message per problem
"""

import pandas as pd

from src.contract import PLACES_CSV
from src.tools import route_km

# ---------------------------------------------------------------------------
# Mapping from need label (as it appears in constraints["needs"]) to DataFrame column
# ---------------------------------------------------------------------------
NEED_TO_COLUMN: dict[str, str] = {
    "step_free_entrance": "step_free_entrance",
    "adapted_toilets":    "adapted_toilets",
    "adapted_parking":    "adapted_parking",
    "staff_trained":      "staff_trained",
}

# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def check_plan(constraints: dict, place_ids: list[str]) -> list[str]:
    """Pure-pandas verification of a proposed plan. No LLM.

    Checks:
      1. Every place_id exists in marseille_places.csv.
      2. Every required need column is True (not False, not None/unknown).
      3. Total haversine route distance <= constraints["max_km"].

    Args:
        constraints: same dict the agent used to call search_places.
            Keys used here: "needs" (list[str]), "center" (str), "max_km" (float).
        place_ids: list of place id strings the LLM selected.

    Returns:
        [] if the plan passes all checks.
        Otherwise a list of human-readable violation strings, one per problem,
        e.g.:
            "Cafe du Port (abc123): adapted_toilets = unknown"
            "Place xyz999 does not exist"
            "route 1.4 km > 1.0 km budget"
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
    max_km: float = float(constraints.get("max_km", 1.0))
    center: str = constraints.get("center", "Vieux-Port")

    violations: list[str] = []

    # --- Check 1: existence + accessibility ---
    for pid in place_ids:
        if pid not in df.index:
            violations.append(f"Place {pid} does not exist")
            continue

        row = df.loc[pid]
        name = str(row.get("name", pid))

        for need in needs:
            col = NEED_TO_COLUMN.get(need)
            if col is None:
                continue
            value = row[col]
            if value is True:
                pass  # verified accessible
            elif value is False:
                violations.append(f"{name} ({pid}): {col} = False")
            else:
                # None / NaN = unknown = not verified = violation
                violations.append(f"{name} ({pid}): {col} = unknown")

    # --- Check 2: route distance ---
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