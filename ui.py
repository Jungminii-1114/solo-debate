"""Look of the Streamlit surface: one CSS block and small HTML builders. No debate logic here.

Every piece of speech text goes through html.escape before it reaches unsafe_allow_html.
"""

from __future__ import annotations

from html import escape

import streamlit as st

TEAM = {"PRO": "pro", "CON": "con", "MOD": "mod"}
TRAIT_ICON = {"논리형": "🧠", "사례형": "📚", "가치형": "⚖️", "공격형": "🔥"}

CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Black+Han+Sans&family=Noto+Sans+KR:wght@400;700;900&display=swap');
:root { --pro:#ff3d7f; --pro2:#ff8a3d; --con:#2ee6ff; --con2:#7a5cff; --gold:#ffd166; --ink:#eef0ff; --muted:#9aa0c3; --glass:rgba(255,255,255,.06); --line:rgba(255,255,255,.12); }
html, body, .stApp, [class*="css"] { font-family: 'Noto Sans KR', sans-serif; }
.stApp {
  background:
    radial-gradient(900px 600px at 10% -10%, rgba(255,61,127,.28), transparent 60%),
    radial-gradient(900px 600px at 110% 10%, rgba(46,230,255,.22), transparent 60%),
    radial-gradient(700px 500px at 50% 120%, rgba(122,92,255,.30), transparent 60%),
    #07081a;
  background-attachment: fixed;
}
.stApp::before { content:""; position:fixed; inset:0; pointer-events:none; z-index:0;
  background-image: linear-gradient(rgba(255,255,255,.035) 1px, transparent 1px), linear-gradient(90deg, rgba(255,255,255,.035) 1px, transparent 1px);
  background-size: 44px 44px; mask-image: radial-gradient(circle at 50% 40%, #000 30%, transparent 75%); }
[data-testid="stHeader"] { background: transparent; }
.block-container { max-width: 920px; padding-top: 2.2rem; position: relative; z-index: 1; }
h1, h2, h3 { color: var(--ink) !important; }
[data-testid="stHeading"] h2 { text-align:center; font-family:'Noto Sans KR', sans-serif; font-size:2.6rem; font-weight:900;
  background: linear-gradient(90deg, var(--gold), #fff, var(--gold)); background-size:200% 100%; -webkit-background-clip:text; background-clip:text; color:transparent !important; animation: flow 3s linear infinite; }

/* hero */
.hero { text-align:center; padding: 1.2rem 0 1.6rem; }
.hero .kicker { letter-spacing:.5em; font-size:.78rem; color:var(--muted); font-weight:700; }
.hero h1.logo { font-family:'Noto Sans KR', sans-serif; font-weight:900; letter-spacing:-.02em; font-size: 4.2rem; line-height:1.05; margin:.35rem 0 .2rem;
  background: linear-gradient(90deg, var(--pro), var(--gold), var(--con), var(--con2), var(--pro)); background-size: 300% 100%;
  -webkit-background-clip:text; background-clip:text; color:transparent !important; animation: flow 6s linear infinite; }
.hero p { color: var(--muted); font-size: 1.05rem; }
.chips { display:flex; gap:.6rem; justify-content:center; flex-wrap:wrap; margin-top:1rem; }
.chip { padding:.45rem .9rem; border-radius:999px; background:var(--glass); border:1px solid var(--line); color:var(--ink); font-weight:700; font-size:.88rem; backdrop-filter: blur(8px); }
.chip b { color: var(--gold); }
.soon { display:flex; flex-wrap:wrap; gap:.4rem; margin:.4rem 0 1.2rem; }
.soon span { font-size:.78rem; color:var(--muted); border:1px dashed var(--line); border-radius:8px; padding:.25rem .6rem; }

/* widgets */
[data-testid="stRadio"] label p { color: var(--ink); font-weight:700; }
[data-testid="stRadio"] div[role="radiogroup"] { gap:.5rem; }
[data-testid="stRadio"] div[role="radiogroup"] > label { background:var(--glass); border:1px solid var(--line); border-radius:12px; padding:.45rem .8rem; transition: all .2s; }
[data-testid="stRadio"] div[role="radiogroup"] > label:hover { border-color: var(--con); box-shadow: 0 0 14px rgba(46,230,255,.35); }
[data-testid="stWidgetLabel"] p { color: var(--gold) !important; font-weight:900 !important; letter-spacing:.06em; }
.stButton > button, [data-testid="stFormSubmitButton"] > button {
  border-radius: 14px; font-weight: 900; padding: .6rem 1.2rem; border:1px solid var(--line);
  background: var(--glass); color: var(--ink); transition: transform .15s, box-shadow .2s; }
.stButton > button:hover, [data-testid="stFormSubmitButton"] > button:hover { transform: translateY(-2px); box-shadow: 0 8px 24px rgba(46,230,255,.25); border-color: var(--con); color: var(--ink); }
button[kind="primary"], button[kind="primaryFormSubmit"], button[data-testid="stBaseButton-primary"], button[data-testid="stBaseButton-primaryFormSubmit"] {
  background: linear-gradient(90deg, var(--pro), var(--pro2)) !important; border: none !important; color:#fff !important;
  box-shadow: 0 0 0 1px rgba(255,255,255,.15) inset, 0 8px 30px rgba(255,61,127,.45); animation: pulse 2.4s ease-in-out infinite; }
.stTextArea textarea { background: rgba(10,12,35,.75) !important; color: var(--ink) !important; border-radius: 14px !important; font-size: 1rem; }
[data-testid="stForm"] { background: var(--glass); border:1px solid var(--line); border-radius: 18px; backdrop-filter: blur(10px); }
[data-testid="stProgress"] > div > div > div > div { background: linear-gradient(90deg, var(--con2), var(--con), var(--pro)) !important; box-shadow: 0 0 12px rgba(46,230,255,.6); }
[data-testid="stProgress"] p { color: var(--muted); font-weight:700; }
[data-testid="stAlert"] { background: linear-gradient(90deg, rgba(255,61,127,.18), rgba(255,138,61,.12)); border:1px solid rgba(255,61,127,.55); border-radius:14px; animation: glow 1.6s ease-in-out infinite alternate; }
[data-testid="stAlert"] p { color: var(--ink); font-weight:700; }

/* team memo button and notes */
.st-key-team_memo_launcher {
  position: fixed; left: 1rem; top: 50%; transform: translateY(-50%); z-index: 3; width: max-content !important;
}
.st-key-team_memo_launcher button {
  background: #161833; border: 1px solid rgba(255,209,102,.55); border-radius: 14px;
  color: var(--ink); box-shadow: 0 6px 22px rgba(0,0,0,.3); padding: .55rem .7rem;
}
.st-key-team_memo_launcher button:hover,
.st-key-team_memo_launcher button:focus-visible { border-color: var(--gold); color: var(--ink); }
.st-key-team_memo_launcher [data-testid="stIconMaterial"] { color: var(--gold); }
.st-key-team_memo_board { width: min(21rem, calc(100vw - 3rem)) !important; }
.st-key-team_memo_board .st-key-team_memo_entries { max-height: 10rem; overflow-y: auto; }
.st-key-team_memo_board [data-testid="stForm"] { background: transparent; border: 0; backdrop-filter: none; }
.team-memo-card {
  background: var(--glass); border: 1px solid var(--line); border-radius: 12px;
  padding: .6rem .75rem; color: var(--ink); line-height: 1.55; overflow-wrap: anywhere;
}
.team-memo-card .memo-meta { display: flex; flex-wrap: wrap; gap: .5rem; margin-bottom: .25rem; font-size: .78rem; }
.team-memo-card .memo-meta span { color: var(--gold); }
@media (max-width: 1100px) {
  .st-key-team_memo_launcher { left: .5rem; }
  .st-key-team_memo_launcher button [data-testid="stMarkdownContainer"] {
    position: absolute; width: 1px; height: 1px; overflow: hidden; clip-path: inset(50%);
  }
}
@media (max-width: 650px) {
  .st-key-team_memo_launcher { top: auto; bottom: max(1rem, env(safe-area-inset-bottom)); transform: none; }
}

/* hide Streamlit running-man icons beside Stop */
[data-testid="stStatusWidgetRunningIcon"],[data-testid="stStatusWidgetRunningManIcon"],[data-testid="stStatusWidgetNewYearsIcon"]{display:none !important}

/* debate header */
.prep-brief { color: var(--ink); line-height: 1.65; font-size: .94rem; }
.prep-motion { margin-bottom: 1rem; padding: .85rem 1rem; border-radius: 14px; font-weight: 900;
  background: linear-gradient(100deg, rgba(255,61,127,.2), rgba(46,230,255,.12)); }
.prep-section { margin-bottom: 1rem; }
.prep-label { display: block; font-weight: 900; margin-bottom: .35rem; color: var(--gold); }
.prep-sides { display: grid; grid-template-columns: 1fr 1fr; gap: .7rem; margin-bottom: 1rem; }
.prep-side { background: var(--glass); border: 1px solid var(--line); border-radius: 14px; padding: .65rem .8rem; }
.prep-side.pro .prep-label { color: var(--pro); }
.prep-side.con .prep-label { color: var(--con); }
.prep-brief ul { margin: 0; padding-left: 1.2rem; }
.prep-brief li + li { margin-top: .4rem; }
.prep-source { color: var(--muted); font-size: .8rem; }
.prep-brief a { color: var(--con); }
.prep-cite { margin-left: .35rem; white-space: nowrap; font-size: .78rem; }
.prep-references { margin: .4rem 0 0; padding-left: 1.4rem; overflow-wrap: anywhere; }
@media (max-width: 650px) { .prep-sides { grid-template-columns: 1fr; } }

.stage { position:relative; border-radius:22px; padding:1.3rem 1.4rem; margin-bottom:1rem; background: linear-gradient(135deg, rgba(255,61,127,.16), rgba(122,92,255,.14) 50%, rgba(46,230,255,.16)); border:1px solid var(--line); overflow:hidden; }
.stage .live { display:inline-flex; align-items:center; gap:.4rem; font-size:.75rem; font-weight:900; color:#fff; background:#ff2d55; padding:.2rem .6rem; border-radius:6px; letter-spacing:.15em; }
.stage .live::before { content:""; width:8px; height:8px; border-radius:50%; background:#fff; animation: blink 1s infinite; }
.stage h2 { font-size:1.45rem; margin:.6rem 0 .2rem; line-height:1.4; color: var(--ink); }
.stage .sub { color: var(--muted); font-size:.85rem; }
.board { display:grid; grid-template-columns: 1fr auto 1fr; gap:.8rem; align-items:center; margin:.4rem 0 1.2rem; }
.team { display:flex; flex-direction:column; gap:.35rem; }
.team .tname { font-weight:900; letter-spacing:.2em; font-size:.8rem; }
.team.pro .tname { color: var(--pro); } .team.con .tname { color: var(--con); text-align:right; }
.seat { display:flex; justify-content:space-between; align-items:center; padding:.45rem .7rem; border-radius:12px; background:var(--glass); border:1px solid var(--line); font-size:.85rem; color:var(--ink); }
.team.pro .seat { border-left:3px solid var(--pro); } .team.con .seat { border-right:3px solid var(--con); }
.seat.me { background: linear-gradient(90deg, rgba(255,61,127,.45), rgba(255,138,61,.25)); box-shadow: 0 0 18px rgba(255,61,127,.45); font-weight:900; }
.team.con .seat.me { background: linear-gradient(90deg, rgba(46,230,255,.25), rgba(122,92,255,.4)); box-shadow: 0 0 18px rgba(46,230,255,.45); }
.vs { font-family:'Black Han Sans', sans-serif; font-size:2.6rem; background: linear-gradient(180deg, var(--gold), var(--pro)); -webkit-background-clip:text; background-clip:text; color:transparent; filter: drop-shadow(0 0 10px rgba(255,209,102,.5)); }

/* speech cards */
.speech { display:flex; gap:.8rem; margin:.9rem 0; animation: rise .45s ease-out both; }
.speech.con { flex-direction: row-reverse; }
.speech.mod { justify-content:center; }
.avatar { flex:0 0 46px; height:46px; border-radius:50%; display:grid; place-items:center; font-size:1.25rem; font-weight:900; color:#fff; }
.pro .avatar { background: linear-gradient(135deg, var(--pro), var(--pro2)); box-shadow: 0 0 16px rgba(255,61,127,.6); }
.con .avatar { background: linear-gradient(135deg, var(--con), var(--con2)); box-shadow: 0 0 16px rgba(46,230,255,.6); }
.mod .avatar { background: linear-gradient(135deg, var(--gold), #ff9f1c); box-shadow: 0 0 16px rgba(255,209,102,.6); }
.bubble { max-width: 78%; padding: .85rem 1.05rem; border-radius: 18px; background: rgba(14,16,40,.78); border:1px solid var(--line); color:var(--ink); backdrop-filter: blur(8px); line-height:1.7; }
.pro .bubble { border-top-left-radius:4px; box-shadow: -4px 0 0 var(--pro), 0 10px 30px rgba(0,0,0,.35); }
.con .bubble { border-top-right-radius:4px; box-shadow: 4px 0 0 var(--con), 0 10px 30px rgba(0,0,0,.35); }
.mod .bubble { max-width: 86%; border-color: rgba(255,209,102,.45); }
.speech.me .bubble { background: linear-gradient(135deg, rgba(255,61,127,.22), rgba(14,16,40,.85)); border-color: rgba(255,61,127,.6); }
.speech.con.me .bubble { background: linear-gradient(135deg, rgba(46,230,255,.18), rgba(14,16,40,.85)); border-color: rgba(46,230,255,.6); }
.who { display:flex; flex-wrap:wrap; gap:.4rem; align-items:center; margin-bottom:.35rem; font-weight:900; font-size:.9rem; }
.con .who { justify-content:flex-end; }
.badge { font-size:.7rem; font-weight:900; padding:.15rem .5rem; border-radius:6px; letter-spacing:.05em; }
.badge.stage-b { background: rgba(255,255,255,.1); color: var(--gold); }
.badge.you { background:#fff; color:#07081a; }
.badge.warn { background: rgba(255,138,61,.25); color: var(--pro2); }
.speech.cut .bubble { border:1.5px dashed var(--gold); box-shadow: 0 0 22px rgba(255,209,102,.35); }
.speech.cut .badge.stage-b { background: var(--gold); color:#07081a; }
.text { word-break: keep-all; }
.typing::after { content:"▍"; color: var(--con); animation: blink .8s infinite; }

/* judgment */
.verdict { text-align:center; border-radius:24px; padding:1.6rem 1rem 1.3rem; margin:1rem 0; background: radial-gradient(circle at 50% 0%, rgba(255,209,102,.35), transparent 60%), rgba(14,16,40,.8); border:1px solid rgba(255,209,102,.5); box-shadow: 0 0 40px rgba(255,209,102,.25); animation: rise .6s ease-out both; }
.verdict .trophy { font-size:3.4rem; animation: bob 2s ease-in-out infinite; }
.verdict .win { font-family:'Black Han Sans', sans-serif; font-size:2.6rem; background: linear-gradient(90deg, var(--gold), #fff, var(--gold)); background-size:200% 100%; -webkit-background-clip:text; background-clip:text; color:transparent; animation: flow 3s linear infinite; }
.totals { display:flex; justify-content:center; align-items:center; gap:1.4rem; margin-top:.6rem; }
.totals .n { font-family:'Black Han Sans', sans-serif; font-size:3.2rem; }
.totals .n.pro { color: var(--pro); text-shadow: 0 0 18px rgba(255,61,127,.7); } .totals .n.con { color: var(--con); text-shadow: 0 0 18px rgba(46,230,255,.7); }
.totals .lab { color: var(--muted); font-weight:900; font-size:.8rem; letter-spacing:.2em; }
.bars { display:grid; gap:.7rem; margin: 1rem 0 1.2rem; }
.bar { display:grid; grid-template-columns: 2.4rem 1fr 3.2rem 1fr 2.4rem; align-items:center; gap:.5rem; color:var(--ink); font-weight:900; }
.bar .track { height:12px; border-radius:999px; background: rgba(255,255,255,.08); overflow:hidden; display:flex; }
.bar .track.l { justify-content:flex-end; }
.bar .fill { height:100%; border-radius:999px; animation: grow 1s ease-out both; }
.bar .fill.pro { background: linear-gradient(90deg, var(--pro2), var(--pro)); box-shadow: 0 0 10px var(--pro); }
.bar .fill.con { background: linear-gradient(90deg, var(--con), var(--con2)); box-shadow: 0 0 10px var(--con); }
.bar .k { text-align:center; color: var(--muted); font-size:.85rem; }
.bar .v.l { text-align:right; color: var(--pro); } .bar .v.r { color: var(--con); }
.summary { color: var(--ink); background: var(--glass); border:1px solid var(--line); border-radius:16px; padding:1rem 1.1rem; line-height:1.8; }
.fb { display:grid; grid-template-columns: repeat(3, 1fr); gap:.7rem; margin:.6rem 0 1.2rem; }
.fb .card { border-radius:16px; padding:.9rem; background: var(--glass); border:1px solid var(--line); color: var(--ink); line-height:1.6; font-size:.9rem; animation: rise .5s ease-out both; }
.fb .card:nth-child(2) { animation-delay:.1s } .fb .card:nth-child(3) { animation-delay:.2s }
.fb .card .h { font-weight:900; margin-bottom:.35rem; }
.fb .card.s .h { color:#5dff9d; } .fb .card.i .h { color: var(--pro2); } .fb .card.t .h { color: var(--con); }
@media (max-width: 700px) { .fb { grid-template-columns: 1fr; } .hero h1.logo { font-size: 3rem; } }

@keyframes flow { to { background-position: 300% 0; } }
@keyframes pulse { 50% { box-shadow: 0 0 0 1px rgba(255,255,255,.15) inset, 0 8px 42px rgba(255,61,127,.75); } }
@keyframes glow { to { box-shadow: 0 0 24px rgba(255,61,127,.45); } }
@keyframes blink { 50% { opacity: 0; } }
@keyframes rise { from { opacity:0; transform: translateY(14px); } to { opacity:1; transform:none; } }
@keyframes bob { 50% { transform: translateY(-6px) rotate(-4deg); } }
@keyframes grow { from { width:0 } }
</style>
"""


def html(s: str) -> None:
    st.markdown(s, unsafe_allow_html=True)


def inject() -> None:
    html(CSS)


def hero(coming_soon: list[str]) -> None:
    soon = "".join(f"<span>준비 중 · {escape(t)}</span>" for t in coming_soon)
    html(f"""<div class="hero"><div class="kicker">SOLO · DEBATE · ARENA</div>
<h1 class="logo">솔로 토론 아레나</h1>
<p>친구가 없어도 3:3 팀 토론. 나머지 5명과 사회자는 AI입니다.</p>
<div class="chips"><span class="chip">⚔️ <b>3:3 · 4:4</b> 팀 토론</span><span class="chip">🤖 나 빼고 <b>모두 AI</b></span>
<span class="chip">⏱️ 시간·속도 <b>조절</b> · <b>500</b>자</span><span class="chip">⚡ 끼어들기 <b>0~3</b>회</span></div></div>
<div class="soon">{soon}</div>""")


def stage_banner(motion: str, roster) -> None:
    def team(side: str) -> str:
        rows = []
        for a in roster.seats:
            if not a.seat.startswith(side):
                continue
            me = a.controller == "human"
            label = "나" if me else escape(a.name)
            icon = TRAIT_ICON.get(a.trait_label or "", "")
            rows.append(f'<div class="seat{" me" if me else ""}"><span>{escape(a.seat[-1])}번 · {label}</span>'
                        f'<span>{icon} {escape(a.trait_label or "")}</span></div>')
        name = "찬성 PRO" if side == "PRO" else "반대 CON"
        return f'<div class="team {TEAM[side]}"><div class="tname">{name}</div>{"".join(rows)}</div>'
    html(f"""<div class="stage"><span class="live">LIVE</span><h2>{escape(motion)}</h2>
<div class="sub">🎙️ 사회자 · AI  |  입론 → 반론 → 재반론 → 최종 발언 → 판정</div></div>
<div class="board">{team("PRO")}<div class="vs">VS</div>{team("CON")}</div>""")


def _lines(text: str) -> str:
    # One-line HTML: a blank line would end Streamlit's HTML block and let markdown parse the speech.
    return "<br>".join(escape(line) for line in text.strip().splitlines() if line.strip())


def preparation(topic: dict) -> None:
    brief = topic["brief"]
    sources = {ref["id"]: ref for ref in brief.get("sources", []) if ref["url"].startswith("https://")}

    def source_link(ref: dict, *, compact: bool = False) -> str:
        title = f"{ref['kind']} · {ref['publisher']} · {ref['title']}"
        label = f"[{ref['id']}]" if compact else title
        return (f'<a href="{escape(ref["url"])}" title="{escape(title)}" target="_blank" '
                f'rel="noopener noreferrer">{escape(label)}</a>')

    sides = []
    for side, label in (("PRO", "찬성에서 볼 점"), ("CON", "반대에서 볼 점")):
        cards = []
        for card in topic["evidence"][side][:2]:
            ref = sources.get(card.get("source_id"))
            cite = f'<span class="prep-cite">{source_link(ref, compact=True)}</span>' if ref else ""
            cards.append(f"<li><strong>{escape(card['title'])}</strong><br>{_lines(card['body'])}{cite}</li>")
        sides.append(f'<div class="prep-side {TEAM[side]}"><span class="prep-label">{label}</span><ul>{"".join(cards)}</ul></div>')
    questions = "".join(f"<li>{escape(q)}</li>" for q in brief["questions"])
    references = "".join(f"<li>{source_link(ref)}</li>" for ref in sources.values())
    source_list = f'<ol class="prep-references">{references}</ol>' if references else ""
    html(f'<article class="prep-brief"><div class="prep-motion">{_lines(topic["motion"])}</div>'
         f'<div class="prep-section"><span class="prep-label">배경</span>{_lines(brief["background"])}</div>'
         f'<div class="prep-sides">{"".join(sides)}</div>'
         f'<div class="prep-section"><span class="prep-label">토론 전 생각해 볼 질문</span><ul>{questions}</ul></div>'
         f'<div class="prep-source">{escape(brief["source"])}{source_list}</div></article>')


def memo_card(author: str, kind: str, text: str) -> None:
    html(f'<div class="team-memo-card"><div class="memo-meta"><strong>{escape(author)}</strong>'
         f'<span>{escape(kind)}</span></div><div>{_lines(text)}</div></div>')


def speech_html(*, side: str, name: str, who: str, stage: str, text: str, me: bool = False,
                cut: bool = False, tags: tuple[str, ...] = (), typing: bool = False) -> str:
    cls = " ".join(c for c in ("speech", TEAM.get(side, "mod"), "me" if me else "", "cut" if cut else "") if c)
    badges = "".join(f'<span class="badge warn">{escape(t)}</span>' for t in tags)
    you = '<span class="badge you">YOU</span>' if me else ""
    avatar = "🎙️" if side == "MOD" else ("⚡" if cut else escape(name[:1] or "?"))
    return (f'<div class="{cls}"><div class="avatar">{avatar}</div><div class="bubble">'
            f'<div class="who">{escape(who)}<span class="badge stage-b">{escape(stage)}</span>{you}{badges}</div>'
            f'<div class="text{" typing" if typing else ""}">{_lines(text)}</div></div></div>')


def verdict(j: dict, rubric_labels: dict) -> None:
    w = j["winner"]
    trophy = "🤝" if w == "DRAW" else "🏆"
    bars = []
    for k, label in rubric_labels.items():
        p, c = j["team_scores"]["PRO"].get(k, 0), j["team_scores"]["CON"].get(k, 0)
        bars.append(f'<div class="bar"><span class="v l">{p}</span><div class="track l"><div class="fill pro" style="width:{p * 20}%"></div></div>'
                    f'<span class="k">{escape(label)}</span><div class="track"><div class="fill con" style="width:{c * 20}%"></div></div><span class="v r">{c}</span></div>')
    html(f"""<div class="verdict"><div class="trophy">{trophy}</div>
<div class="totals"><div><div class="n pro">{j["totals"]["PRO"]}</div><div class="lab">찬성</div></div>
<div class="vs">:</div><div><div class="n con">{j["totals"]["CON"]}</div><div class="lab">반대</div></div></div></div>
<div class="bars">{"".join(bars)}</div><div class="summary">{escape(j.get("summary", ""))}</div>""")


def feedback(fb: dict, labels: dict) -> None:
    look = {"strength": ("s", "👍"), "improvement": ("i", "🛠️"), "try_sentence": ("t", "💬")}
    cards = "".join(f'<div class="card {look.get(k, ("s", "✨"))[0]}"><div class="h">{look.get(k, ("s", "✨"))[1]} {escape(labels.get(k, k))}</div>{escape(v)}</div>'
                    for k, v in fb.items())
    html(f'<div class="fb">{cards}</div>')
