"""Shared contract for the team. Frozen at 10:15: announce any change before making it.

Person A implements: search_places, route_km, check_plan  (src/tools.py, src/checks.py)
Person B implements: run_agent                             (src/loop.py)
Person C uses all of them in baselines, evaluation and the demo notebook.
"""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "data"
PLACES_CSV = DATA_DIR / "marseille_places.csv"
MOCK_CSV = DATA_DIR / "mock_places.csv"
TEST_REQUESTS = DATA_DIR / "test_requests.json"
TRACES_DIR = ROOT / "reports" / "traces"

# Standard place row. Accessibility values: True / False / None (None = unknown = NOT verified).
PLACE_COLUMNS = [
    "id", "name", "activity", "address", "postcode", "lat", "lon",
    "step_free_entrance", "adapted_toilets", "adapted_parking", "staff_trained",
]
NEED_COLUMNS = ["step_free_entrance", "adapted_toilets", "adapted_parking", "staff_trained"]

# Starting points (approximate; Person A checks them). No geocoding API.
LANDMARKS = {
    "Vieux-Port": (43.2951, 5.3740),
    "Saint-Charles": (43.3027, 5.3806),
    "Castellane": (43.2858, 5.3838),
    "Joliette": (43.3046, 5.3667),
    "Notre-Dame-de-la-Garde": (43.2840, 5.3712),
    "Prado": (43.2719, 5.3925),
}

MAX_ATTEMPTS = 4
RADIUS_STEP_KM = 0.5
MAX_RADIUS_KM = 2.0

# Example constraints JSON (the model produces it; tools and checks consume it).
EXAMPLE_CONSTRAINTS = {
    "categories": ["café", "musée"],
    "center": "Vieux-Port",
    "max_km": 1.0,
    "needs": ["step_free_entrance", "adapted_toilets"],
    "need_type": "mobility",  # mobility | visual | hearing
}

# Result statuses returned by run_agent.
STATUSES = ("completed", "no_safe_match", "attempt_limit")

# Deterministic mapping from user-facing category keywords → exact Acceslibre activity labels.
# Used by check_plan for a model-free, reproducible category check.
# Keys are lowercase, accent-free; values are exact strings from the CSV.
CATEGORY_ACTIVITIES: dict[str, list[str]] = {
    "cafe":          ["cafe, bar, brasserie", "bar tabac", "salon de the", "vente de cafes et thes"],
    "café":          ["cafe, bar, brasserie", "bar tabac", "salon de the", "vente de cafes et thes"],
    "bar":           ["cafe, bar, brasserie", "bar tabac", "discotheque"],
    "restaurant":    ["restaurant", "hotel restaurant", "restauration rapide", "traiteur, gastronomie"],
    "musee":         ["musee"],
    "musée":         ["musee"],
    "bibliotheque":  ["bibliotheque mediatheque"],
    "bibliothèque":  ["bibliotheque mediatheque"],
    "pharmacie":     ["pharmacie"],
    "hopital":       ["hopital", "etablissement de sante", "centre medical", "maison de sante ou centre de sante"],
    "hôpital":       ["hopital", "etablissement de sante", "centre medical", "maison de sante ou centre de sante"],
    "medecin":       ["medecin generaliste", "centre medical", "maison de sante ou centre de sante"],
    "médecin":       ["medecin generaliste", "centre medical", "maison de sante ou centre de sante"],
    "supermarche":   ["supermarche", "superette", "hypermarche", "epicerie", "epicerie fine"],
    "supermarché":   ["supermarche", "superette", "hypermarche", "epicerie", "epicerie fine"],
    "hotel":         ["hotel", "hotel restaurant", "auberge de jeunesse, centre international de sejour",
                      "chambre d'hotes, gite, pension, meuble de tourisme", "residence de tourisme"],
    "hôtel":         ["hotel", "hotel restaurant", "auberge de jeunesse, centre international de sejour",
                      "chambre d'hotes, gite, pension, meuble de tourisme", "residence de tourisme"],
    "cinema":        ["cinema"],
    "cinéma":        ["cinema"],
    "theatre":       ["theatre", "salle de spectacle", "opera", "auditorium et salle de conference"],
    "théâtre":       ["theatre", "salle de spectacle", "opera", "auditorium et salle de conference"],
    "sport":         ["club de sport", "gymnase", "piscine, centre aquatique", "stade",
                      "salle multisports", "salle de remise en forme", "salle de combat",
                      "bowling", "activites nautiques"],
    "piscine":       ["piscine, centre aquatique"],
    "boulangerie":   ["boulangerie patisserie"],
    "banque":        ["banques, caisses d'epargne"],
    "poste":         ["bureau de poste"],
    "mairie":        ["mairie", "collectivite territoriale"],
    "parking":       ["parking & stationnement"],
    "toilettes":     ["toilettes publiques"],
}

# Function signatures (implemented elsewhere):
#   search_places(constraints: dict, k: int = 15) -> list[dict]
#   route_km(center: str, place_ids: list[str]) -> float
#   check_plan(constraints: dict, place_ids: list[str]) -> list[str]   # [] = pass
#   run_agent(request: str, max_attempts: int = 4, ask_user=input) -> tuple[dict, list[dict]]
#     result = {"status", "constraints", "place_ids", "answer", "violations"}
#     trace  = [{"step", "action", "input", "output", "tokens_in", "tokens_out", "seconds"}, ...]