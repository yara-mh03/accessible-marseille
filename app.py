"""
app.py — Accessible Marseille interactive demo
Run with:  streamlit run app.py
"""

import streamlit as st
import streamlit.components.v1 as components
from pathlib import Path

from src.loop import run_agent
from src.map import build_map

st.set_page_config(
    page_title="Accessible Marseille",
    page_icon="♿",
    layout="wide",
)

st.title("♿ Accessible Marseille")
st.markdown(
    "Trouvez un itinéraire accessible à Marseille grâce à l'IA. "
    "Décrivez votre demande en français ci-dessous."
)

# --- Input form ---
with st.form("request_form"):
    request = st.text_area(
        "Votre demande",
        placeholder=(
            "Ex : Je suis en fauteuil roulant. "
            "Je voudrais visiter un musée et prendre un café "
            "près du Vieux-Port, avec entrée sans marche et toilettes adaptées."
        ),
        height=120,
    )
    submitted = st.form_submit_button("🔍 Trouver un itinéraire", type="primary")

if submitted and request.strip():

    with st.spinner("L'agent recherche un itinéraire accessible…"):
        result, trace = run_agent(request)

    # --- Answer ---
    st.markdown("---")

    if result["status"] == "completed":
        st.success("✅ Itinéraire trouvé !")
        st.markdown(result["answer"].replace("\n", "  \n"))

        # --- Map ---
        map_path = Path("reports/map_demo.html")
        violations = result.get("violations", [])
        constraints = result["constraints"]
        place_ids = result["place_ids"]

        build_map(constraints, place_ids, violations, output_path=map_path)

        st.markdown("### 🗺️ Carte de l'itinéraire")
        map_html = map_path.read_text(encoding="utf-8")
        components.html(map_html, height=500, scrolling=False)

    else:
        st.error("❌ " + result["answer"])
        if result.get("violations"):
            st.markdown("**Raisons :**")
            for v in result["violations"]:
                st.markdown(f"- {v}")

    # --- Trace (collapsible) ---
    with st.expander("🔎 Trace de l'agent (détails techniques)"):
        for step in trace:
            st.markdown(f"**Étape {step['step']} — {step['action']}**")
            st.json(step["output"])

elif submitted:
    st.warning("Veuillez entrer une demande.")