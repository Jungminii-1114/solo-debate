"""N-02 assign_roster (docs/small-nodes/N-02.md). Pure, no LLM."""

from __future__ import annotations

import random
import secrets

from ..contracts import NodeResult, Roster, SeatAssignment, StepDiagnostic, ValidatedSetup

TRAIT_KEYS = ("logic", "case", "value", "attack")


def list_seats(team_size: int) -> list[str]:
    return ["MOD"] + [f"PRO-{i}" for i in range(1, team_size + 1)] + [f"CON-{i}" for i in range(1, team_size + 1)]


def pick_traits(rng: random.Random, n: int, available: list[str]) -> list[str]:
    if n > len(available):
        raise ValueError("not enough traits")
    return rng.sample(available, n)


def pick_names(rng: random.Random, n: int, pool: list[str]) -> list[str]:
    if n > len(pool):
        raise ValueError("not enough names")
    return rng.sample(pool, n)


def assign_roster(setup: ValidatedSetup, personas: dict) -> NodeResult[Roster]:
    seed = setup.seed if setup.seed is not None else secrets.randbits(32)
    rng = random.Random(seed)
    traits_cfg = personas.get("traits", {})
    available = [k for k in TRAIT_KEYS if k in traits_cfg]

    seats = list_seats(setup.team_size)
    ai_seats = {team: [s for s in seats if s.startswith(team) and s != setup.user_seat_id] for team in ("PRO", "CON")}

    try:
        traits = {team: dict(zip(ai_seats[team], pick_traits(rng, len(ai_seats[team]), available)))
                  for team in ("PRO", "CON")}
    except ValueError:
        return NodeResult.fail("pick_traits", "PERSONA_DATA_INVALID")
    diags = {"pick_traits": StepDiagnostic(status="success")}

    all_ai = ai_seats["PRO"] + ai_seats["CON"]
    try:
        names = dict(zip(all_ai, pick_names(rng, len(all_ai), personas.get("names", []))))
    except ValueError:
        return NodeResult.fail("pick_names", "PERSONA_DATA_INVALID", diagnostics=diags)
    diags["pick_names"] = StepDiagnostic(status="success", count=len(all_ai))

    assignments = []
    for seat in seats:
        if seat == "MOD":
            assignments.append(SeatAssignment(seat=seat, team=None, controller="ai", name="사회자",
                                              trait=None, trait_label=None))
        elif seat == setup.user_seat_id:
            assignments.append(SeatAssignment(seat=seat, team=seat[:3], controller="human", name="나",
                                              trait=None, trait_label=None))
        else:
            trait = traits[seat[:3]][seat]
            assignments.append(SeatAssignment(seat=seat, team=seat[:3], controller="ai", name=names[seat],
                                              trait=trait, trait_label=traits_cfg[trait]["label"]))
    return NodeResult(status="success", diagnostics=diags, data=Roster(seed=seed, seats=assignments))
