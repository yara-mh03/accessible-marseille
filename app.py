"""
app.py — Accessible Marseille interactive demo (Streamlit).
Run from the repo root:  streamlit run app.py

Same agent as the notebook (src/loop.py). When the agent needs a clarification
(e.g. no starting point), the question is shown on the page and the agent waits
for the user's actual reply before continuing.
"""

import json

import streamlit as st
import streamlit.components.v1 as components

from src.contract import ROOT
from src.loop import run_agent
from src.map import build_map

MAP_PATH = ROOT / "reports" / "map_app.html"

EXAMPLES = {
    "Musée + café (Vieux-Port)": "Je suis en fauteuil roulant. Je voudrais visiter un musée et prendre un café près du "
                                 "Vieux-Port, avec entrée sans marche et toilettes adaptées, le tout à moins de 1 km.",
    "Sans point de départ (clarification)": "Je suis en fauteuil, trouve-moi un endroit accessible pour manger.",
    "English request": "I use a wheelchair. Find me a restaurant with accessible toilets around Castellane.",
}


class NeedsClarification(Exception):
    """Raised inside run_agent to pause it and ask the question on the page."""
    def __init__(self, question: str):
        super().__init__(question)
        self.question = question


def ask_on_page(question: str) -> str:
    raise NeedsClarification(question)


def answer_with(reply: str):
    """ask_user replacement used on the second run: returns the user's typed reply."""
    def ask(question: str) -> str:
        return reply
    return ask


def run(request: str, reply: str | None = None) -> None:
    """Run the agent; store either its result or a pending clarification question."""
    st.session_state.pop("result", None)
    st.session_state.pop("question", None)
    try:
        with st.spinner("L'agent cherche des lieux vérifiés… / The agent is searching…"):
            result, trace = run_agent(request, ask_user=answer_with(reply) if reply else ask_on_page)
        st.session_state["result"], st.session_state["trace"] = result, trace
    except NeedsClarification as q:
        st.session_state["question"] = q.question
        st.session_state["pending_request"] = request


def summarise(output):
    """Keep the trace readable: counts instead of full candidate lists."""
    if isinstance(output, list) and output and isinstance(output[0], dict) and "id" in output[0]:
        return f"{len(output)} candidates"
    return output


# ---------------------------------------------------------------------------
st.set_page_config(page_title="Accessible Marseille", page_icon="♿", layout="wide")
st.title("♿ Accessible Marseille")
st.markdown(
    "Trouvez des lieux **vérifiés accessibles** à Marseille (données Acceslibre). "
    "Écrivez votre demande en français ou en anglais.  \n"
    "Lieux : café, restaurant, musée, bibliothèque, pharmacie · Départ : Vieux-Port, Saint-Charles, Castellane, "
    "Joliette, Notre-Dame-de-la-Garde, Prado."
)

example = st.selectbox("Exemple (optionnel)", ["—"] + list(EXAMPLES))
with st.form("request_form"):
    request = st.text_area("Votre demande", value=EXAMPLES.get(example, ""), height=110)
    submitted = st.form_submit_button("🔍 Trouver des lieux", type="primary")

if submitted:
    if request.strip():
        run(request.strip())
    else:
        st.warning("Veuillez entrer une demande.")

# --- Clarification: wait for the user's actual reply ---
if "question" in st.session_state:
    st.info("❓ " + st.session_state["question"])
    with st.form("clarification_form"):
        reply = st.text_input("Votre réponse / Your answer")
        sent = st.form_submit_button("Envoyer")
    if sent and reply.strip():
        run(st.session_state["pending_request"], reply.strip())
        st.rerun()

# --- Result ---
if "result" in st.session_state:
    result, trace = st.session_state["result"], st.session_state["trace"]
    st.markdown("---")
    if result["status"] == "completed":
        st.success("✅ Lieux vérifiés trouvés")
        st.markdown(result["answer"].replace("\n", "  \n"))
        build_map(result["constraints"], result["place_ids"], result.get("violations", []), output_path=MAP_PATH)
        st.markdown("### 🗺️ Carte")
        components.html(MAP_PATH.read_text(encoding="utf-8"), height=480)
    else:
        st.error(f"❌ {result['status']}: {result['answer']}")
        for v in result.get("violations", []):
            st.markdown(f"- {v}")

    calls = [s for s in trace if "model" in s]
    tokens = sum((s.get("tokens_in") or 0) + (s.get("tokens_out") or 0) for s in calls)
    st.caption(f"{len(calls)} model calls · {tokens} tokens · {len(trace)} steps")

    with st.expander("🔎 Trace de l'agent"):
        for step in trace:
            st.markdown(f"**{step['step']}. {step['action']}**")
            out = summarise(step.get("output"))
            if isinstance(out, (dict, list)):
                st.code(json.dumps(out, ensure_ascii=False, indent=1, default=str)[:1500], language="json")
            else:
                st.write(out)
