"""
map.py — Person A (Aylin)
Folium map of the agent's plan.

- Green markers : places that passed check_plan
- Red markers   : places that failed check_plan
- Blue line     : route center → p1 → p2 → ...

Usage (standalone, for testing):
    python -m src.map

Usage (from loop.py / demo notebook):
    from src.map import build_map
    build_map(constraints, place_ids, violations, output_path)
"""

from pathlib import Path

import folium
import pandas as pd

from src.contract import LANDMARKS, PLACES_CSV

_DEFAULT_OUTPUT = Path(__file__).resolve().parents[1] / "reports" / "map_demo.html"


def build_map(
    constraints: dict,
    place_ids: list[str],
    violations: list[str],
    output_path: Path | str | None = None,
) -> Path:
    """Build a folium map of the agent's plan and save it as an HTML file.

    Places are shown as green markers if they passed check_plan, red if they
    failed. A blue polyline traces the route from the starting landmark through
    each selected place in order.

    Args:
        constraints : the constraints dict used by the agent. Must contain
                      "center" (landmark name) and "needs" (list of
                      accessibility columns to display in popups).
        place_ids   : place ids selected by the agent, in visit order.
        violations  : output of check_plan — empty list means all passed.
                      Each violation string must contain the failing place id
                      so the map can colour it red.
        output_path : where to save the HTML file.
                      Defaults to reports/map_demo.html.

    Returns:
        Path to the saved HTML file.
    """
    output_path = Path(output_path) if output_path else _DEFAULT_OUTPUT
    output_path.parent.mkdir(parents=True, exist_ok=True)

    center_name = constraints.get("center", "Vieux-Port")
    center_lat, center_lon = LANDMARKS.get(center_name, (43.2951, 5.3740))

    df = pd.read_csv(PLACES_CSV, dtype={"postcode": str}).set_index("id")

    # Determine which place ids have violations
    failed_ids: set[str] = set()
    for msg in violations:
        for pid in place_ids:
            if pid in msg:
                failed_ids.add(pid)

    # Map centred on the starting landmark
    m = folium.Map(
        location=[center_lat, center_lon],
        zoom_start=15,
        tiles="Esri WorldStreetMap",
    )

    # Starting point — blue star
    folium.Marker(
        location=[center_lat, center_lon],
        tooltip=f"Start: {center_name}",
        icon=folium.Icon(color="blue", icon="star"),
    ).add_to(m)

    route_coords: list[tuple[float, float]] = [(center_lat, center_lon)]

    for pid in place_ids:
        if pid not in df.index:
            continue
        row = df.loc[pid]
        lat, lon = float(row["lat"]), float(row["lon"])
        route_coords.append((lat, lon))

        passed = pid not in failed_ids
        color = "green" if passed else "red"
        status = "✓ accessible" if passed else "✗ check failed"

        needs = constraints.get("needs", [])
        need_lines = []
        for need in needs:
            val = row.get(need)
            if str(val) == "True":
                symbol = "✓"
            elif str(val) == "False":
                symbol = "✗"
            else:
                symbol = "?"
            need_lines.append(f"{symbol} {need.replace('_', ' ')}")

        popup_html = (
            f"<b>{row.get('name', pid)}</b><br>"
            f"{row.get('address', '')}<br>"
            f"<i>{row.get('activity', '')}</i><br>"
            + "<br>".join(need_lines)
            + f"<br><b>{status}</b>"
        )

        folium.Marker(
            location=[lat, lon],
            tooltip=row.get("name", pid),
            popup=folium.Popup(popup_html, max_width=250),
            icon=folium.Icon(color=color, icon="info-sign"),
        ).add_to(m)

    if len(route_coords) > 1:
        folium.PolyLine(
            locations=route_coords,
            color="blue",
            weight=3,
            opacity=0.6,
            tooltip="Route",
        ).add_to(m)

    m.save(str(output_path))
    return output_path


# ---------------------------------------------------------------------------
# Standalone test (python -m src.map)
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    from src.checks import check_plan
    from src.tools import search_places

    constraints = {
        "categories": ["café", "musée"],
        "center": "Vieux-Port",
        "max_km": 1.5,
        "needs": ["step_free_entrance"],
    }

    candidates = search_places(constraints, k=15)
    cafes = [p for p in candidates if "caf" in p["activity"].lower() or "bar" in p["activity"].lower()]
    musees = [p for p in candidates if "muse" in p["activity"].lower()]
    place_ids = (
        [cafes[0]["id"], musees[0]["id"]] if cafes and musees
        else [p["id"] for p in candidates[:3]]
    )
    violations = check_plan(constraints, place_ids)

    out = build_map(constraints, place_ids, violations)
    print(f"Map saved to: {out}")
    print(f"Violations: {violations if violations else 'none — all passed'}")