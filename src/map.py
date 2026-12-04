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

    Args:
        constraints : the constraints dict used by the agent. Must contain
                      "center" (landmark name) and "needs" (list of
                      accessibility columns to display in popups).
        place_ids   : place ids selected by the agent, in visit order.
        violations  : output of check_plan — empty list means all passed.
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

    failed_ids: set[str] = set()
    for msg in violations:
        for pid in place_ids:
            if pid in msg:
                failed_ids.add(pid)

    # CartoDB Positron — clean, modern, free, no API key
    m = folium.Map(
        location=[center_lat, center_lon],
        zoom_start=16,
        tiles="Esri WorldStreetMap",
    )

    # Legend (top-right)
    legend_html = """
    <div style="position:fixed;top:10px;right:10px;z-index:1000;
                background:white;padding:12px 16px;border-radius:8px;
                box-shadow:0 2px 8px rgba(0,0,0,0.2);font-family:Arial,sans-serif;font-size:13px;">
      <b style="font-size:14px;">Accessible Marseille</b><br><br>
      <span style="color:#2196F3;">&#9733;</span> Starting point<br>
      <span style="color:#4CAF50;">&#9679;</span> Accessible ✓<br>
      <span style="color:#F44336;">&#9679;</span> Check failed ✗<br>
      <span style="color:#2196F3;">&#9644;</span> Walking route
    </div>
    """
    m.get_root().html.add_child(folium.Element(legend_html))

    # Starting point — blue star
    folium.Marker(
        location=[center_lat, center_lon],
        tooltip=f"<b>Start:</b> {center_name}",
        icon=folium.Icon(color="blue", icon="star", prefix="fa"),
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
        status_text = "✓ Accessible" if passed else "✗ Check failed"
        status_color = "#4CAF50" if passed else "#F44336"

        needs = constraints.get("needs", [])
        need_rows = ""
        for need in needs:
            val = row.get(need)
            if str(val) == "True":
                symbol, col = "✓", "#4CAF50"
            elif str(val) == "False":
                symbol, col = "✗", "#F44336"
            else:
                symbol, col = "?", "#FF9800"
            label = need.replace("_", " ").title()
            need_rows += f'<tr><td style="color:{col};padding:2px 6px;">{symbol}</td><td>{label}</td></tr>'

        popup_html = f"""
        <div style="font-family:Arial,sans-serif;min-width:200px;">
          <b style="font-size:14px;">{row.get('name', pid)}</b><br>
          <span style="color:#666;font-size:12px;">{row.get('activity', '')}</span><br>
          <span style="color:#888;font-size:11px;">{row.get('address', '')}</span>
          <hr style="margin:6px 0;">
          <table style="font-size:12px;">{need_rows}</table>
          <div style="margin-top:6px;font-weight:bold;color:{status_color};">{status_text}</div>
        </div>
        """

        folium.Marker(
            location=[lat, lon],
            tooltip=f"<b>{row.get('name', pid)}</b>",
            popup=folium.Popup(popup_html, max_width=280),
            icon=folium.Icon(color=color, icon="circle", prefix="fa"),
        ).add_to(m)

    if len(route_coords) > 1:
        folium.PolyLine(
            locations=route_coords,
            color="#2196F3",
            weight=4,
            opacity=0.8,
            dash_array="8",
            tooltip="Walking route",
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
        "max_km": 2.0,
        "needs": ["step_free_entrance"],
    }

    candidates = search_places(constraints, k=20)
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