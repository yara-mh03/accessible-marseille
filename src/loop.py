import json
import time
from src.tools import search_places, route_km
from src.checks import check_plan

from src.contract import (
    LANDMARKS,
    NEED_COLUMNS,
    MAX_ATTEMPTS,
    MAX_RADIUS_KM,
    RADIUS_STEP_KM,
    TRACES_DIR,
)

from src.llm import call_model

from src.prompts import (
    SYSTEM_PROMPT,
    CONSTRAINTS_SCHEMA,
    SELECTION_SCHEMA,
    build_parse_prompt,
    build_selection_prompt,
)

DEFAULT_MAX_KM = 1.0  # contract: default walking budget when the user gives none


def add_trace(
    trace,
    action,
    input_data,
    output_data,
    seconds=0.0,
    metadata=None
):
    """Record one step of the agent loop."""

    entry = {
        "step": len(trace) + 1,
        "action": action,
        "input": input_data,
        "output": output_data,
        "tokens_in": None,
        "tokens_out": None,
        "seconds": seconds,
    }

    if metadata is not None:
        entry.update(metadata)

    trace.append(entry)
def save_trace(trace, filename):
    """Save an agent trace as a JSON file."""

    TRACES_DIR.mkdir(
        parents=True,
        exist_ok=True
    )

    path = TRACES_DIR / filename

    path.write_text(
        json.dumps(
            trace,
            indent=2,
            ensure_ascii=False
        ),
        encoding="utf-8"
    )

    return path
def print_trace(trace):
    """Display the main steps of an agent execution."""

    for entry in trace:

        print(
            f"\nStep {entry['step']} "
            f"| {entry['action']}"
        )

        print(
            f"Time: {entry['seconds']:.3f}s"
        )

        print(
            f"Tokens in: {entry['tokens_in']}"
        )

        print(
            f"Tokens out: {entry['tokens_out']}"
        )

        print("Output:")

        print(json.dumps(
            entry["output"],
            indent=2,
            ensure_ascii=False
        ))

def missing_constraints(constraints):
    """Identify missing or invalid constraints."""

    missing = []

    if constraints.get("center") not in LANDMARKS:
        missing.append("center")

    if not constraints.get("categories"):
        missing.append("categories")

    if (
       not constraints.get("needs")
       and constraints.get("need_type") not in ("visual", "hearing")
    ):
       missing.append("needs")

    if constraints.get("need_type") not in (
        "mobility", "visual", "hearing"
    ):
        missing.append("need_type")

    distance = constraints.get("max_km")

    if distance is None or distance <= 0:
        missing.append("max_km")

    return missing

def clarification_question(missing, english=False):
    """Build a question for missing constraints."""

    questions_fr = {
        "center": (
            "Quel est votre point de départ parmi : "
            + ", ".join(LANDMARKS)
            + " ?"
        ),
        "categories": "Quels types de lieux souhaitez-vous visiter ?",
        "needs": "Quels équipements d'accessibilité sont indispensables ?",
        "need_type": "Quels sont vos besoins de mobilité, visuels ou auditifs ?",
        "max_km": "Quelle distance maximale souhaitez-vous parcourir ?",
    }

    questions_en = {
        "center": (
            "What is your starting point among: "
            + ", ".join(LANDMARKS)
            + "?"
        ),
        "categories": "What types of places would you like to visit?",
        "needs": "What accessibility features do you require?",
        "need_type": "Do you have mobility, visual or hearing needs?",
        "max_km": "What is your maximum travel distance?",
    }

    questions = questions_en if english else questions_fr

    return "\n".join(questions[key] for key in missing)

def parse_request(request, trace, ask_user=input, english=False):
    """Extract constraints and ask for clarification if needed."""

    full_request = request

    for attempt in range(2):

        constraints, metadata = call_model(
            prompt=build_parse_prompt(full_request),
            system=SYSTEM_PROMPT,
            schema=CONSTRAINTS_SCHEMA,
        )

        # No distance given -> contract default (1 km), not a question for the user.
        if constraints.get("max_km") is None:
            constraints["max_km"] = DEFAULT_MAX_KM

        add_trace(
            trace,
            action="parse",
            input_data=full_request,
            output_data=constraints,
            metadata=metadata,
        )

        missing = missing_constraints(constraints)

        if not missing:
            return constraints, full_request

        # Stop if clarification has already been attempted
        if attempt == 1:
            break

        question = clarification_question(missing, english)

        start = time.perf_counter()

        reply = ask_user(question + "\n")

        wait_seconds = time.perf_counter() - start

        add_trace(
            trace,
            action="clarification",
            input_data=question,
            output_data=reply,
            seconds=wait_seconds,
            metadata={
                "user_reply_source": (
                    "live" if ask_user is input else "simulated"
                ),
                "wait_seconds": wait_seconds,
            },
        )

        full_request += (
            "\nClarification question: " + question
            + "\nUser reply: " + str(reply)
        )

    return constraints, full_request

def verified_candidates(candidates, constraints):
    """Identify candidates with verified accessibility."""

    return [
        place for place in candidates
        if all(
            place.get(need) is True
            for need in constraints["needs"]
        )
    ]


def missing_categories(candidates, constraints):
    """Identify categories without verified candidates."""

    from src.tools import _matches_category

    safe_candidates = verified_candidates(
        candidates,
        constraints
    )

    missing = []

    for category in constraints["categories"]:

        matches = [
            place for place in safe_candidates
            if _matches_category(
                place["activity"],
                category
            )
        ]

        if not matches:
            missing.append(category)

    return missing


def find_candidates(constraints, trace):
    """Search candidates and widen the radius if necessary."""

    constraints = constraints.copy()

    while True:

        start = time.perf_counter()

        candidates = search_places(constraints, k=100)

        add_trace(
            trace,
            action="search_places",
            input_data=constraints.copy(),
            output_data=candidates,
            seconds=time.perf_counter() - start,
        )

        safe_candidates = verified_candidates(
            candidates,
            constraints
        )

        missing = missing_categories(
            candidates,
            constraints
        )

        add_trace(
            trace,
            action="candidate_analysis",
            input_data={
                "total_candidates": len(candidates)
            },
            output_data={
                "verified_candidates": len(safe_candidates),
                "unverified_candidates": (
                    len(candidates) - len(safe_candidates)
                ),
                "missing_categories": missing,
            },
        )

        if not missing:
            return candidates, constraints

        old_radius = constraints["max_km"]

        if old_radius >= MAX_RADIUS_KM:
            return candidates, constraints

        new_radius = min(
            old_radius + RADIUS_STEP_KM,
            MAX_RADIUS_KM
        )

        constraints["max_km"] = new_radius

        add_trace(
            trace,
            action="widen_radius",
            input_data={"max_km": old_radius},
            output_data={"max_km": new_radius},
        )

def verify_selection(constraints, place_ids, candidates):
    """Verify the LLM selection independently."""

    violations = []

    expected_count = len(constraints["categories"])

    if len(place_ids) != expected_count:
        violations.append(
            f"Expected {expected_count} places, "
            f"but received {len(place_ids)}."
        )

    candidate_ids = {
        str(place["id"]) for place in candidates
    }

    # Number of selected places
    if not 1 <= len(place_ids) <= 3:
        violations.append(
            "Select between 1 and 3 places."
        )

    # Duplicate places
    if len(place_ids) != len(set(place_ids)):
        violations.append(
            "Duplicate place IDs are not allowed."
        )

    # IDs must come from the candidates
    for pid in place_ids:

        if pid not in candidate_ids:
            violations.append(
                f"Place {pid} is not in the candidates."
            )

    # Check category coverage
    from src.tools import _matches_category

    selected = [
        place for place in candidates
        if str(place["id"]) in place_ids
    ]

    remaining = selected.copy()

    for category in constraints["categories"]:

        match = next(
            (
                place for place in remaining
                if _matches_category(
                    place["activity"], category
                )
            ),
            None
        )

        if match is None:
            violations.append(
                f"Missing requested category: {category}"
            )
        else:
            remaining.remove(match)

    # Independent accessibility and distance checks
    violations.extend(
        check_plan(constraints, place_ids)
    )

    return violations

def build_answer(
    constraints,
    place_ids,
    candidates,
    original_radius
):
    """Build the final answer using verified data only."""

    lines = ["Voici les lieux vérifiés selon vos critères :"]

    places_by_id = {
        str(place["id"]): place
        for place in candidates
    }

    for i, pid in enumerate(place_ids, start=1):

        place = places_by_id[pid]

        lines.append(
            f"\n{i}. {place['name']}"
        )

        lines.append(
            f"Adresse : {place['address']}"
        )

        lines.append(
            f"Activité : {place['activity']}"
        )

        for need in constraints["needs"]:

            if place.get(need) is True:
                lines.append(f"- {need} : vérifié")

    distance = route_km(
        constraints["center"],
        place_ids
    )

    lines.append(
        f"\nDistance totale estimée : {distance:.2f} km."
    )

    if constraints["max_km"] > original_radius:

        lines.append(
            f"Attention : le rayon de recherche a été "
            f"élargi de {original_radius} km "
            f"à {constraints['max_km']} km."
        )

    lines.append(
        "Les informations proviennent d'Acceslibre "
        "et ne sont pas vérifiées sur le terrain."
    )

    lines.append(
        "Les distances sont calculées à vol d'oiseau. "
        "L'accessibilité du trajet n'est pas garantie."
    )

    return "\n".join(lines)

def run_agent(
    request: str,
    max_attempts: int = MAX_ATTEMPTS,
    ask_user=input
) -> tuple[dict, list[dict]]:

    """Run the Accessible Marseille agent loop."""

    trace = []

    def finish(status, constraints, ids, answer, violations):

        result = {
            "status": status,
            "constraints": constraints,
            "place_ids": ids,
            "answer": answer,
            "violations": violations,
        }

        add_trace(
            trace,
            action="finish",
            input_data=None,
            output_data=result,
        )

        return result, trace

    # --------------------------------------------------
    # 1. Parse and clarify the user request
    # --------------------------------------------------

    constraints, full_request = parse_request(
        request,
        trace,
        ask_user=ask_user,
    )

    missing = missing_constraints(constraints)

    if missing:

        return finish(
            "no_safe_match",
            constraints,
            [],
            "Les informations disponibles sont insuffisantes.",
            [f"Missing constraint: {key}" for key in missing],
        )

    # Visual and hearing needs cannot be fully verified
    # with the current accessibility columns.

    if constraints["need_type"] in ("visual", "hearing"):

        return finish(
            "no_safe_match",
            constraints,
            [],
            "Les données disponibles ne permettent pas "
            "de vérifier suffisamment ces besoins.",
            ["Accessibility need type not sufficiently covered"],
        )

    original_radius = constraints["max_km"]

    # --------------------------------------------------
    # 2. Search candidates
    # --------------------------------------------------

    candidates, search_constraints = find_candidates(
        constraints,
        trace
    )

    search_radius = search_constraints["max_km"]

    # Keep the original distance constraint
    constraints["max_km"] = original_radius

    if not candidates:

        return finish(
            "no_safe_match",
            constraints,
            [],
            "Aucun établissement correspondant n'a été trouvé.",
            ["No candidates found"],
        )

    # Keep only candidates within the original radius
    candidates = [
        place for place in candidates
        if place["distance_km"] <= original_radius
    ]

    # Check whether each category has verified candidates
    missing = missing_categories(
        candidates,
        constraints
    )

    if missing:

        answer = (
            "Aucun parcours répondant à tous vos critères "
            "n'a été trouvé parmi les candidats examinés."
        )

        if search_radius > original_radius:
            answer += (
                f" La recherche a été étendue à {search_radius} km, "
                f"mais votre limite de {original_radius} km "
                "a été conservée."
            )

        return finish(
            "no_safe_match",
            constraints,
            [],
            answer,
            [
                f"No verified candidate for category: {category}"
                for category in missing
            ],
        )
   
    # --------------------------------------------------
    # 3. Propose -> Check -> Revise
    # --------------------------------------------------

    violations = []
    previous_ids = []

    for attempt in range(1, max_attempts + 1):

        # LLM proposes a selection
        selection, metadata = call_model(
            prompt=build_selection_prompt(
                full_request,
                constraints,
                candidates,
                violations=violations,
                previous_ids=previous_ids,
            ),
            system=SYSTEM_PROMPT,
            schema=SELECTION_SCHEMA,
        )

        add_trace(
            trace,
            action="select" if attempt == 1 else "revise",
            input_data=constraints,
            output_data=selection,
            metadata={
                **metadata,
                "attempt": attempt,
            },
        )

        place_ids = selection["place_ids"]

        # Python independently checks the selection
        start = time.perf_counter()

        violations = verify_selection(
            constraints,
            place_ids,
            candidates,
        )

        add_trace(
            trace,
            action="check_plan",
            input_data={
                "constraints": constraints,
                "place_ids": place_ids,
            },
            output_data=violations,
            seconds=time.perf_counter() - start,
            metadata={"attempt": attempt},
        )

        # Stop if every constraint passes
        if not violations:

            answer = build_answer(
                constraints,
                place_ids,
                candidates,
                original_radius,
            )

            return finish(
                "completed",
                constraints,
                place_ids,
                answer,
                [],
            )

        # Otherwise, send violations to the next LLM call
        previous_ids = place_ids

    # --------------------------------------------------
    # 4. Maximum number of attempts reached
    # --------------------------------------------------

    return finish(
        "attempt_limit",
        constraints,
        [],
        "Aucun parcours entièrement vérifié n'a pu "
        "être proposé après les tentatives autorisées.",
        violations,
    )

if __name__ == "__main__":

    request = (
        "Je suis en fauteuil roulant. "
        "Je souhaite visiter un musée puis aller "
        "dans un café près du Vieux-Port. "
        "Les deux établissements doivent avoir une "
        "entrée sans marche et des toilettes adaptées. "
        "La distance totale du parcours ne doit pas "
        "dépasser 1 km."
    )
    result, trace = run_agent(request)

    print("\n--- FINAL RESULT ---")

    print(json.dumps(
        result,
        indent=2,
        ensure_ascii=False
    ))

    print_trace(trace)

    path = save_trace(
        trace,
        "test_revision_agent.json"
    )

    print("\nTrace saved:", path)