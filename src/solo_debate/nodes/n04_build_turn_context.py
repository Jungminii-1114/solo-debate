"""N-04 build_turn_context (docs/small-nodes/N-04.md). Pure, no LLM.

Visibility rule: public transcript for everyone; team memos and evidence only for the same team.
"""

from __future__ import annotations

from ..config import PACKAGE_DIR, SPEECH_MAX_CHARS
from ..contracts import TEAM_MEMO_LABELS, DebateSession, NodeResult, StepDiagnostic, TurnContext, TurnSlot
from ..order import STAGE_LABELS

TEAM_LABELS = {"PRO": "찬성", "CON": "반대"}
STAGE_INSTRUCTIONS = {
    "constructive": "우리 측의 핵심 주장 2~3개와 그 근거를 제시하라.",
    "rebuttal": "상대 입론의 가장 약한 지점을 골라 반박하고, 우리 주장을 보강하라.",
    "rerebuttal": "상대 반론에 답하고, 아직 남은 쟁점에서 우리가 앞서는 이유를 보여라.",
    "closing": "지금까지의 쟁점을 정리하고, 우리 측이 이겨야 하는 이유를 최종적으로 말하라.",
}


def _template(name: str) -> str:
    return (PACKAGE_DIR / "prompts" / name).read_text(encoding="utf-8")


def visible_transcript(session: DebateSession) -> str:
    lines = [f"{e.index}. [{e.seat} {STAGE_LABELS[e.stage]}] {e.text}" for e in session.transcript]
    return "\n".join(lines) or "(아직 없음)"


def team_memos(session: DebateSession, team: str) -> str:
    return "\n".join(
        f"- {m.seat} [{TEAM_MEMO_LABELS[m.kind]}] {m.memo}" for m in session.team_memos.get(team, [])
    ) or "(없음)"


def render_opening(session: DebateSession) -> str:
    names = {t: ", ".join(s.name for s in session.roster.seats if s.team == t) for t in ("PRO", "CON")}
    return _template("moderator_opening.md").strip().format(
        team_size=session.team_size, motion=session.motion, pro_names=names["PRO"], con_names=names["CON"],
        n_speeches=len(session.order) - 2, max_chars=SPEECH_MAX_CHARS)


def build_turn_context(session: DebateSession, slot: TurnSlot, topic: dict, personas: dict,
                       *, proxy_for: str | None = None) -> NodeResult[TurnContext]:
    try:
        if slot.stage == "opening":
            text = render_opening(session)
            return NodeResult(status="success", diagnostics={"render_opening": StepDiagnostic(status="success")},
                              data=TurnContext(speaker_seat="MOD", slot=slot, is_opening=True, opening_text=text))
        system_t, turn_t = _template("debater_system.md"), _template("debater_turn.md")
    except FileNotFoundError:
        return NodeResult.fail("load_template", "PROMPT_TEMPLATE_MISSING")

    team = slot.seat[:3]
    speaker = slot.seat
    if proxy_for:
        ai_mates = sorted(s.seat for s in session.roster.seats if s.team == team and s.controller == "ai")
        if not ai_mates:
            return NodeResult.fail("pick_proxy", "NO_PROXY_SPEAKER")
        speaker = ai_mates[0]
    seat = session.roster.get(speaker)
    trait = personas["traits"][seat.trait]

    diags = {}
    cards = topic.get("evidence", {}).get(team, [])
    if cards:
        evidence = "\n".join(f"- {c['title']}: {c['body']}" for c in cards)
        diags["evidence"] = StepDiagnostic(status="success", count=len(cards))
    else:
        evidence = "(없음)"
        diags["evidence"] = StepDiagnostic(status="skipped", reason="NO_EVIDENCE")

    proxy_note = ""
    if proxy_for:
        proxy_note = (f"\n팀원 \"{session.roster.get(proxy_for).name}\"이 시간 안에 발언하지 못해 네가 그 자리"
                      f"({slot.seat} {STAGE_LABELS[slot.stage]})를 대신한다. 팀원의 앞선 발언이 있으면 그 논지를 이어간다.")

    system = system_t.strip().format(
        team_size=session.team_size, team_label=TEAM_LABELS[team], seat_no=speaker.split("-")[1], name=seat.name,
        trait_label=trait["label"], trait_style=trait["style"], motion=session.motion, max_chars=SPEECH_MAX_CHARS,
        memo_types=", ".join(f"[{label}]" for label in TEAM_MEMO_LABELS.values()))
    user = turn_t.strip().format(
        stage_label=STAGE_LABELS[slot.stage], stage_instruction=STAGE_INSTRUCTIONS[slot.stage],
        transcript=visible_transcript(session), memos=team_memos(session, team), evidence=evidence,
        proxy_note=proxy_note)
    diags["build_prompt"] = StepDiagnostic(status="success")
    return NodeResult(status="success", diagnostics=diags, data=TurnContext(
        speaker_seat=speaker, slot=slot, system=system, user=user, prompt_chars=len(system) + len(user)))
