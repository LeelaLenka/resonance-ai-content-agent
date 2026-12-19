"""Resonance - Streamlit app.

    streamlit run app.py
"""

from __future__ import annotations

import html
import json
from datetime import datetime

import altair as alt
import pandas as pd
import streamlit as st

from resonance.agent import ContentAgent, Draft
from resonance.config import RESULTS_DIR, settings
from resonance.llm import GroqChat, LLMError
from resonance.memory import LocalMemory, MemoryItem, list_brands, open_memory
from resonance.scoring import score_draft

# ----------------------------------------------------------------------------- palette
CHARCOAL = "#171717"   # page
FOREST = "#06110C"     # sidebar, wells
MOCHA = "#5B4632"      # surfaces, rules
GOLD = "#F4D9A0"       # text, headlines
AMBER = "#C8792C"      # memory ON, primary actions, learned
CRIMSON = "#A31C1B"    # memory OFF, failures

st.set_page_config(page_title="Resonance - the content strategist that remembers", page_icon="🎯", layout="wide")

st.markdown(f"""
<style>
@import url('https://fonts.googleapis.com/css2?family=Cormorant+Garamond:ital,wght@0,500;0,600;0,700;1,500&family=Manrope:wght@400;500;600;700&display=swap');

:root {{
  --charcoal:{CHARCOAL}; --forest:{FOREST}; --mocha:{MOCHA};
  --gold:{GOLD}; --amber:{AMBER}; --crimson:{CRIMSON};
}}
html, body, [class*="css"], .stMarkdown, .stText, p, li, label, input, textarea, button {{
  font-family: 'Manrope', sans-serif !important;
}}
.stApp {{ background: var(--charcoal); color: var(--gold); }}
.block-container {{ padding-top: 2.2rem; max-width: 1280px; }}
h1, h2, h3, h4 {{ font-family: 'Cormorant Garamond', serif !important; color: var(--gold) !important;
  font-weight: 600 !important; letter-spacing: .2px; }}
h1 {{ font-size: 3.1rem !important; line-height: 1.05 !important; margin-bottom: .2rem !important; }}
h3 {{ font-size: 1.75rem !important; }}
h4 {{ font-size: 1.35rem !important; }}

section[data-testid="stSidebar"] {{ background: var(--forest); border-right: 1px solid var(--mocha); }}
section[data-testid="stSidebar"] * {{ color: var(--gold); }}

.lede {{ font-size: 1.05rem; color: var(--gold); opacity: .72; max-width: 62ch; margin: 0 0 1.6rem 0; }}
.rule {{ height: 1px; background: var(--mocha); margin: 1.6rem 0 1.2rem; border: 0; }}

/* buttons */
.stButton > button, .stFormSubmitButton > button {{
  border-radius: 2px; border: 1px solid var(--amber); background: transparent; color: var(--gold);
  font-weight: 600; padding: .45rem 1.1rem;
}}
.stButton > button:hover {{ background: rgba(200,121,44,.15); color: var(--gold); border-color: var(--amber); }}
.stButton > button[kind="primary"] {{ background: var(--amber); color: var(--charcoal); border-color: var(--amber); }}
.stButton > button[kind="primary"]:hover {{ background: var(--gold); border-color: var(--gold); color: var(--charcoal); }}
.stButton > button:focus-visible {{ outline: 2px solid var(--gold); outline-offset: 2px; }}

/* inputs */
textarea, input, div[data-baseweb="select"] > div {{
  background: var(--forest) !important; color: var(--gold) !important; border-color: var(--mocha) !important;
  border-radius: 2px !important;
}}
div[data-testid="stExpander"] details {{ border: 1px solid var(--mocha); border-radius: 2px; background: transparent; }}
div[data-testid="stExpander"] summary {{ color: var(--gold); }}
.stTabs [data-baseweb="tab"] {{ color: var(--gold); }}
.stTabs [aria-selected="true"] {{ color: var(--amber) !important; }}
div[data-testid="stAlert"] {{ background: var(--forest); border: 1px solid var(--mocha); color: var(--gold); border-radius: 2px; }}

/* draft duel */
.duel-head {{ display:flex; align-items:baseline; gap:.9rem; margin:.2rem 0 .8rem; }}
.duel-score {{ font-family:'Cormorant Garamond', serif; font-size:4.6rem; line-height:.9; font-weight:600; }}
.duel-score small {{ font-size:1.4rem; opacity:.55; }}
.duel-label {{ font-size:.95rem; opacity:.85; }}
.duel-delta {{ display:inline-block; margin-top:.25rem; font-weight:700; color:var(--amber); }}
.off .duel-score {{ color: var(--crimson); }}
.on  .duel-score {{ color: var(--amber); }}
.caption-box {{ white-space:pre-wrap; padding:1.1rem 1.2rem; font-size:1rem; line-height:1.55;
  background: var(--forest); border-left: 3px solid var(--mocha); color: var(--gold); min-height: 9rem; }}
.on .caption-box {{ border-left-color: var(--amber); }}
.off .caption-box {{ border-left-color: var(--crimson); }}
.plan {{ margin:.7rem 0 .4rem; font-size:.9rem; color:var(--gold); opacity:.85; }}
.plan b {{ color: var(--amber); font-weight:600; }}
.off .plan b {{ color: var(--gold); }}

/* memory cards */
.mem {{ padding:.6rem .85rem; margin:.4rem 0; font-size:.9rem; line-height:1.45; background: var(--forest);
  border-left:3px solid var(--mocha); color: var(--gold); }}
.mem.observation, .mem.mental_model {{ border-left-color: var(--amber); }}
.mem.experience {{ border-left-color: var(--gold); }}
.mem .kind {{ font-weight:700; font-size:.78rem; color: var(--amber); margin-right:.5rem; }}
.mem.experience .kind {{ color: var(--gold); }}
.mem.world .kind {{ color: var(--gold); opacity:.6; }}
.mem .when {{ font-size:.75rem; opacity:.55; }}

/* sidebar memory meter */
.meter {{ margin-top:.4rem; }}
.meter-row {{ display:flex; justify-content:space-between; font-size:.85rem; margin:.35rem 0 .15rem; }}
.meter-bar {{ height:6px; background: var(--charcoal); }}
.meter-bar span {{ display:block; height:6px; }}
.brandmark {{ font-family:'Cormorant Garamond', serif; font-size:2.1rem; font-weight:700; color:var(--gold); line-height:1; }}
.brandsub {{ font-size:.85rem; opacity:.7; margin:.35rem 0 1.2rem; }}
.bank {{ font-size:.8rem; opacity:.75; border:1px solid var(--mocha); padding:.45rem .6rem; margin:.8rem 0; }}

/* playbook */
.playbook {{ background: var(--forest); padding: .6rem 1.2rem 1rem; border-top: 3px solid var(--amber); }}
.playbook h1, .playbook h2 {{ font-size: 1.6rem !important; }}
.playbook h3 {{ font-size: 1.3rem !important; }}

.big-stat {{ font-family:'Cormorant Garamond', serif; font-size:3.6rem; color:var(--amber); line-height:1; }}
.big-stat-cap {{ font-size:.9rem; opacity:.75; max-width:36ch; }}
@media (max-width: 760px) {{ h1 {{ font-size: 2.2rem !important; }} .duel-score {{ font-size:3.4rem; }} }}
@media (prefers-reduced-motion: reduce) {{ * {{ transition: none !important; animation: none !important; }} }}
</style>
""", unsafe_allow_html=True)


def chart_cfg(chart: alt.Chart, height: int = 300) -> alt.Chart:
    return (chart.properties(height=height, background="transparent")
            .configure_view(stroke=None)
            .configure_axis(labelColor=GOLD, titleColor=GOLD, gridColor=MOCHA, domainColor=MOCHA, tickColor=MOCHA,
                            labelFont="Manrope", titleFont="Manrope", labelFontSize=12, titleFontSize=12,
                            gridOpacity=0.5)
            .configure_legend(labelColor=GOLD, titleColor=GOLD, labelFont="Manrope", titleFont="Manrope")
            .configure_text(font="Manrope"))


# ----------------------------------------------------------------------------- resources
@st.cache_resource(show_spinner=False)
def get_llm() -> GroqChat:
    return GroqChat()


@st.cache_resource(show_spinner=False)
def get_memory(brand_id: str):
    ds = {b["brand"]["id"]: b for b in list_brands()}[brand_id]
    return open_memory(ds["brand"])


@st.cache_data(show_spinner=False)
def get_datasets() -> dict:
    return {b["brand"]["id"]: b for b in list_brands()}


@st.cache_data(ttl=20, show_spinner=False)
def get_stats(brand_id: str) -> dict:
    try:
        return get_memory(brand_id).stats()
    except Exception:  # noqa: BLE001
        return {}


KIND = {"observation": "Learned", "mental_model": "Playbook", "experience": "Client & agency", "world": "Fact"}


def mem_card(m: MemoryItem) -> str:
    when = m.date or ""
    if m.proof_count and m.proof_count > 1:
        when += f"{', ' if when else ''}from {m.proof_count} facts"
    return (f"<div class='mem {m.type}'><span class='kind'>{KIND.get(m.type, m.type)}</span>"
            f"<span class='when'>{html.escape(when)}</span><br>{html.escape(m.text)}</div>")


def show_memories(mems: list[MemoryItem], limit: int = 12) -> None:
    if not mems:
        st.caption("Nothing recalled for this one.")
        return
    st.markdown("".join(mem_card(m) for m in mems[:limit]), unsafe_allow_html=True)
    if len(mems) > limit:
        st.caption(f"{len(mems) - limit} more not shown")


def log_interaction(brand_id: str, kind: str, score: int | None, with_memory: bool) -> None:
    st.session_state.setdefault("history", []).append(
        {"brand": brand_id, "kind": kind, "score": score, "memory": with_memory, "at": datetime.now().strftime("%H:%M:%S")})


def lede(text: str) -> None:
    st.markdown(f"<p class='lede'>{text}</p>", unsafe_allow_html=True)


def render_draft(d: Draft, gt: dict, label: str, side: str, compare_to: int | None = None) -> int:
    fit = score_draft(d.caption, gt, fmt=d.format, day=d.day, time=d.time)
    delta = "" if compare_to is None else f"<div class='duel-delta'>{fit.total - compare_to:+d} points over memory off</div>"
    st.markdown(
        f"<div class='{side}'><div class='duel-head'><div class='duel-score'>{fit.total}<small>/100</small></div>"
        f"<div><div class='duel-label'>{html.escape(label)}<br>brand fit</div>{delta}</div></div>"
        f"<div class='caption-box'>{html.escape(d.caption)}</div>"
        f"<div class='plan'>Post as a <b>{html.escape(d.format.replace('_', ' ') or '?')}</b> on "
        f"<b>{html.escape(d.day or '?')}</b> at <b>{html.escape(d.time or '?')}</b></div></div>",
        unsafe_allow_html=True)
    if d.rationale:
        with st.expander("Why this draft"):
            for r in d.rationale:
                st.markdown(f"- {r}")
    with st.expander("Score breakdown against the client's hidden playbook"):
        st.dataframe(pd.DataFrame(fit.as_rows()), hide_index=True, use_container_width=True)
    return fit.total


# ----------------------------------------------------------------------------- sidebar
datasets = get_datasets()
if not datasets:
    st.error("No brand data found. Run `python data/generate_data.py`, then reload.")
    st.stop()

with st.sidebar:
    st.markdown("<div class='brandmark'>Resonance</div>"
                "<div class='brandsub'>Remembers every post, every result and every client note.</div>",
                unsafe_allow_html=True)
    brand_id = st.selectbox("Client", list(datasets), format_func=lambda k: datasets[k]["brand"]["name"])
    page = st.radio("Workspace", ["Draft studio", "Feedback loop", "Voice check", "Strategy", "What it learned",
                                  "Agency view"])
    ds = datasets[brand_id]
    brand, gt = ds["brand"], ds["ground_truth"]

    try:
        memory = get_memory(brand_id)
        if isinstance(memory, LocalMemory):
            st.warning("Hindsight isn't connected, so Resonance is using offline memory. Check HINDSIGHT_API_KEY in .env.")
        else:
            st.markdown(f"<div class='bank'>Hindsight bank<br><b>{memory.bank_id}</b></div>", unsafe_allow_html=True)
        stats = get_stats(brand_id)
        if stats:
            total = max(1, sum(stats.values()))
            rows = [("Facts", stats.get("world", 0), MOCHA), ("Client & agency", stats.get("experience", 0), GOLD),
                    ("Learned beliefs", stats.get("observation", 0), AMBER)]
            st.markdown("<div class='meter'>" + "".join(
                f"<div class='meter-row'><span>{n}</span><b>{v}</b></div>"
                f"<div class='meter-bar'><span style='width:{100 * v / total:.0f}%;background:{c}'></span></div>"
                for n, v, c in rows) + "</div>", unsafe_allow_html=True)
    except Exception as e:  # noqa: BLE001
        st.error(f"Couldn't open memory: {e}")
        st.stop()

    try:
        llm = get_llm()
    except LLMError as e:
        st.error(str(e))
        st.stop()
    agent = ContentAgent(llm, memory, brand)
    st.markdown("<hr class='rule'>", unsafe_allow_html=True)
    st.caption(f"Client contact: {brand['client_contact']}  \nModel: {settings.primary_model}")


def run(fn, *a, **k):
    """Call the agent and show a clear error instead of a stack trace."""
    try:
        return fn(*a, **k)
    except LLMError as e:
        st.error(f"The language model didn't respond after retries and the fallback model. Wait a minute and try again. ({e})")
    except Exception as e:  # noqa: BLE001
        st.error(f"That didn't work: {e}")
    return None


PRESET_BRIEFS = {
    "brew-and-bloom": ["Promote our new winter drink, the Jaggery Mocha.",
                       "We want more people to buy Araku Cold Brew bean bags for home brewing.",
                       "Announce that our Gachibowli café now opens at 7 AM."],
    "kinetic-wear": ["Launch the new StrideLite 2.0 running shorts.",
                     "Get people to sign up for our December 10K training plan."],
}

# ============================================================================= pages
if page == "Draft studio":
    st.title(f"Draft a post for {brand['name']}")
    lede("Same brief, same model. One draft starts from zero, the other from everything this client has taught "
         "the agency.")
    presets = PRESET_BRIEFS.get(brand_id, [])
    pick = st.selectbox("Start from a brief", presets + ["Write my own"]) if presets else "Write my own"
    brief = st.text_area("Brief", value="" if pick == "Write my own" else pick, height=80)
    compare = st.toggle("Also draft without memory, side by side", value=True)
    if st.button("Draft post", type="primary", disabled=not brief.strip()):
        with st.spinner("Recalling what this client has taught us, then drafting"):
            on = run(agent.draft, brief, use_memory=True)
            off = run(agent.draft, brief, use_memory=False) if compare else None
        if on:
            st.session_state.update(last_draft=on, last_off=off, last_brief=brief)

    on = st.session_state.get("last_draft")
    off = st.session_state.get("last_off")
    if on and on.brief == brief:
        st.markdown("<hr class='rule'>", unsafe_allow_html=True)
        off_score = None
        if off:
            c1, c2 = st.columns(2, gap="large")
            with c1:
                off_score = render_draft(off, gt, "Without memory", "off")
            with c2:
                on_score = render_draft(on, gt, "With Resonance memory", "on", compare_to=off_score)
        else:
            on_score = render_draft(on, gt, "With Resonance memory", "on")
        key = "logged_" + str(id(on))
        if not st.session_state.get(key):
            log_interaction(brand_id, "draft", on_score, True)
            if off_score is not None:
                log_interaction(brand_id, "draft", off_score, False)
            st.session_state[key] = True

        st.markdown("<hr class='rule'>", unsafe_allow_html=True)
        st.subheader("What shaped this draft")
        lede("Recalled from Hindsight. Amber marks beliefs Hindsight formed on its own from many posts and notes.")
        show_memories(on.used or on.memories, limit=10)
        with st.expander(f"Everything recalled ({len(on.memories)} memories)"):
            show_memories(on.memories, limit=60)
        st.info("Next: send this draft to the client in Feedback loop. Their answer becomes memory.")

elif page == "Feedback loop":
    st.title("Teach it what the client said")
    lede("Every approval, rejection and real result is saved to this client's memory, and the next draft "
         "starts from it.")
    d: Draft | None = st.session_state.get("last_draft")
    caption = st.text_area("Draft", value=d.caption if d else "", height=150,
                           placeholder="Draft a post in Draft studio first, or paste a caption here.")
    tab1, tab2 = st.tabs(["Client feedback", "Post results"])
    with tab1:
        decision = st.radio("Client decision", ["rejected", "approved", "comment"], horizontal=True)
        note = st.text_input("What did the client say?",
                             placeholder="Too formal. Mention Lakshmi garu, our Araku farmer, by name.")
        if st.button("Save feedback", type="primary", disabled=not (caption and note)):
            text = run(agent.record_feedback, caption, decision, note)
            if text:
                get_stats.clear()
                st.success("Saved to Hindsight:" if memory.backend == "hindsight" else "Saved to offline memory:")
                st.code(text, language=None)
                log_interaction(brand_id, "feedback", None, True)
    with tab2:
        c = st.columns(4)
        pillar = c[0].selectbox("Content type", ["behind_the_scenes", "origin_story", "education", "community",
                                                 "humor", "product", "promo", "athlete_story", "challenge"],
                                format_func=lambda x: x.replace("_", " "))
        fmt = c[1].selectbox("Format", ["carousel", "reel", "single_image"], format_func=lambda x: x.replace("_", " "))
        day = c[2].selectbox("Day", ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"],
                             index=1)
        tm = c[3].text_input("Time", "08:00")
        m = st.columns(5)
        reach = m[0].number_input("Reach", 0, value=9000, step=100)
        likes = m[1].number_input("Likes", 0, value=520)
        comments = m[2].number_input("Comments", 0, value=64)
        shares = m[3].number_input("Shares", 0, value=31)
        saves = m[4].number_input("Saves", 0, value=88)
        if st.button("Save results", disabled=not caption):
            text = run(agent.record_performance, caption, pillar=pillar, fmt=fmt, day=day, time=tm, reach=reach,
                       likes=likes, comments=comments, shares=shares, saves=saves)
            if text:
                get_stats.clear()
                st.success("Saved to Hindsight:" if memory.backend == "hindsight" else "Saved to offline memory:")
                st.code(text, language=None)

    brief = st.session_state.get("last_brief", "")
    if brief:
        st.markdown("<hr class='rule'>", unsafe_allow_html=True)
        st.subheader("Redraft with the new memory")
        lede(f"Brief: {html.escape(brief)}")
        if st.button("Redraft", type="primary"):
            with st.spinner("Recalling, including the feedback you just saved, then redrafting"):
                new = run(agent.draft, brief, use_memory=True)
            if new:
                before = score_draft(d.caption, gt, fmt=d.format, day=d.day, time=d.time).total if d else None
                c1, c2 = st.columns(2, gap="large")
                with c1:
                    if d:
                        render_draft(d, gt, "Before feedback", "off")
                with c2:
                    after = render_draft(new, gt, "After feedback", "on", compare_to=before)
                st.subheader("Memories used for the redraft")
                show_memories(new.used or new.memories, limit=8)
                st.session_state["last_draft"] = new
                log_interaction(brand_id, "redraft", after, True)

elif page == "Voice check":
    st.title("Check a caption before the client sees it")
    lede("Paste a caption from a junior writer or a freelancer. Resonance checks it against every rule this "
         "client has given and every result, and shows the memory behind each problem.")
    sample = ("SALE! Get 20% discount on all our premium coffee beverages this Monday. "
              "Buy now! ☕🔥🎉😍🙌 #coffee #sale #discount #deal #hyderabad #cafe") if brand_id == "brew-and-bloom" else ""
    cap = st.text_area("Caption", value=sample, height=140)
    c = st.columns(3)
    fmt = c[0].selectbox("Format", ["single_image", "carousel", "reel"], format_func=lambda x: x.replace("_", " "))
    day = c[1].selectbox("Day", ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"])
    tm = c[2].text_input("Time", "18:00")
    if st.button("Check caption", type="primary", disabled=not cap.strip()):
        with st.spinner("Recalling the client's rules and past results"):
            vc = run(agent.check_voice, cap, fmt=fmt, day=day, time=tm)
        if vc:
            before = score_draft(cap, gt, fmt=fmt, day=day, time=tm).total
            after = score_draft(vc.rewrite, gt, fmt=fmt, day=day, time=tm).total
            st.markdown("<hr class='rule'>", unsafe_allow_html=True)
            st.markdown(f"#### {html.escape(vc.verdict)}")
            for it in vc.issues:
                st.markdown(f"**{it['issue']}**")
                if it["evidence"]:
                    show_memories(it["evidence"], limit=3)
            st.markdown("<hr class='rule'>", unsafe_allow_html=True)
            c1, c2 = st.columns(2, gap="large")
            with c1:
                st.markdown(f"<div class='off'><div class='duel-head'><div class='duel-score'>{before}<small>/100</small>"
                            f"</div><div class='duel-label'>Original<br>brand fit</div></div>"
                            f"<div class='caption-box'>{html.escape(cap)}</div></div>", unsafe_allow_html=True)
            with c2:
                st.markdown(f"<div class='on'><div class='duel-head'><div class='duel-score'>{after}<small>/100</small>"
                            f"</div><div><div class='duel-label'>Rewrite<br>brand fit</div>"
                            f"<div class='duel-delta'>{after - before:+d} points</div></div></div>"
                            f"<div class='caption-box'>{html.escape(vc.rewrite)}</div></div>", unsafe_allow_html=True)

elif page == "Strategy":
    st.title(f"Ask about {brand['name']}")
    lede("Hindsight reflect reads this client's whole history, reasons over it, and answers with the memories it "
         "used.")
    qs = [
        "What should we post next week, and on which days and times? Give 3 post ideas.",
        "Why did engagement drop in November, and what did we do about it?",
        "What does the client dislike? List every rule they have given us.",
        "Which content types and formats should we stop doing?",
    ]
    cols = st.columns(2)
    for i, q in enumerate(qs):
        if cols[i % 2].button(q, use_container_width=True):
            st.session_state["strategy_q"] = q
    q = st.text_input("Your question", value=st.session_state.get("strategy_q", ""))
    if st.button("Ask", type="primary", disabled=not q.strip()):
        with st.spinner("Reading months of posts and client notes"):
            ans = run(agent.strategy, q)
        if ans:
            st.markdown("<hr class='rule'>", unsafe_allow_html=True)
            left, right = st.columns([3, 2], gap="large")
            with left:
                st.markdown(ans.text)
            with right:
                if ans.citations:
                    st.subheader(f"Based on {len(ans.citations)} memories")
                    show_memories(ans.citations, limit=12)

elif page == "What it learned":
    st.title(f"What Resonance learned about {brand['name']}")
    lede("Nobody typed these rules in. Hindsight formed them from raw posts, engagement numbers and client notes.")

    curve_file = RESULTS_DIR / f"learning_curve_{brand_id}.json"
    if curve_file.exists():
        curve = json.loads(curve_file.read_text(encoding="utf-8"))
        df = pd.DataFrame(curve["stages"])
        short = {"No memory": "No memory"}
        df["label"] = [short.get(s, s.replace("After ", "").replace("All events + learned observations",
                                                                     "+ learned beliefs")
                                 .replace(" events", " events")) for s in df["stage"]]
        order = list(df["label"])
        first, last = df["mean"].iloc[0], df["mean"].iloc[-1]
        left, right = st.columns([1, 3], gap="large")
        with left:
            st.markdown(f"<div class='big-stat'>+{last - first:.0f}</div>"
                        f"<div class='big-stat-cap'>brand-fit points, from {first:.0f} with no memory to "
                        f"{last:.0f} with full memory. Same briefs, same model, scored against a playbook the "
                        f"agent never sees.</div>", unsafe_allow_html=True)
        with right:
            base = alt.Chart(df).encode(x=alt.X("label:N", sort=order, title=None, axis=alt.Axis(labelAngle=0)))
            band = base.mark_rule(color=MOCHA, strokeWidth=10, opacity=.6).encode(y="min:Q", y2="max:Q")
            line = base.mark_line(color=AMBER, strokeWidth=3).encode(
                y=alt.Y("mean:Q", title="Brand fit (mean)", scale=alt.Scale(domain=[0, 100])))
            pts = base.mark_point(filled=True, size=140, opacity=1).encode(
                y="mean:Q",
                color=alt.condition(alt.datum.events == 0, alt.value(CRIMSON), alt.value(AMBER)),
                tooltip=["stage", "mean", "min", "max", "n"])
            labels = base.mark_text(dy=-16, color=GOLD, fontSize=14, fontWeight="bold").encode(
                y="mean:Q", text=alt.Text("mean:Q", format=".0f"))
            st.altair_chart(chart_cfg(band + line + pts + labels, 300), use_container_width=True)
        st.caption(f"Bars show the range across briefs. Generated {curve.get('generated_at', '')}.")
    else:
        st.info("Run `python scripts/evaluate_learning_curve.py` to measure the learning curve.")

    hist = [h for h in st.session_state.get("history", []) if h["brand"] == brand_id and h["score"] is not None]
    if hist:
        st.subheader("Drafts this session")
        hd = pd.DataFrame(hist)
        hd["draft"] = range(1, len(hd) + 1)
        hd["mode"] = hd["memory"].map({True: "with memory", False: "without memory"})
        ch = alt.Chart(hd).mark_circle(size=160, opacity=1).encode(
            x=alt.X("draft:O", title="Draft", axis=alt.Axis(labelAngle=0)),
            y=alt.Y("score:Q", title="Brand fit", scale=alt.Scale(domain=[0, 100])),
            color=alt.Color("mode:N", scale=alt.Scale(domain=["with memory", "without memory"], range=[AMBER, CRIMSON]),
                            legend=alt.Legend(orient="top", title=None)),
            tooltip=["kind", "score", "mode", "at"])
        st.altair_chart(chart_cfg(ch, 220), use_container_width=True)

    st.markdown("<hr class='rule'>", unsafe_allow_html=True)
    left, right = st.columns([3, 2], gap="large")
    with left:
        st.subheader("Learned beliefs")
        try:
            obs, total = memory.list_by_type("observation", limit=40)
            st.caption(f"{total} so far, newest first")
            show_memories(obs, limit=40)
        except Exception as e:  # noqa: BLE001
            st.warning(f"Couldn't load learned beliefs: {e}")
    with right:
        st.subheader("Brand playbook")
        st.caption("A Hindsight mental model that rewrites itself as memory grows.")
        pb = memory.get_playbook()
        if pb:
            with st.container():
                st.markdown("<div class='playbook'>", unsafe_allow_html=True)
                st.markdown(pb)
                st.markdown("</div>", unsafe_allow_html=True)
        else:
            st.caption("The playbook appears a few minutes after memory is loaded.")

elif page == "Agency view":
    st.title("Every client, in its own memory")
    lede("Each client has a separate Hindsight bank. Kinetic Wear's fondness for sale posts never leaks into "
         "Brew & Bloom, whose client bans price language.")
    rows = []
    for bid, d in datasets.items():
        s = get_stats(bid)
        posts = d["posts"]
        rows.append({
            "Client": d["brand"]["name"], "Industry": d["brand"]["industry"], "City": d["brand"]["city"],
            "Contact": d["brand"]["client_contact"], "Posts": len(posts),
            "Avg engagement %": round(sum(p["metrics"]["engagement_rate_pct"] for p in posts) / len(posts), 2),
            "Facts": s.get("world", 0) + s.get("experience", 0), "Learned beliefs": s.get("observation", 0),
        })
    st.dataframe(pd.DataFrame(rows), hide_index=True, use_container_width=True)

    st.markdown("<hr class='rule'>", unsafe_allow_html=True)
    st.subheader(f"{brand['name']}: the raw history Resonance learned from")
    posts = pd.DataFrame([{"type": p["pillar"].replace("_", " "), "format": p["format"].replace("_", " "),
                           "day": p["day_of_week"], "date": p["date"],
                           "er": p["metrics"]["engagement_rate_pct"]} for p in ds["posts"]])
    avg = posts["er"].mean()
    c1, c2 = st.columns(2, gap="large")
    with c1:
        by_type = posts.groupby("type", as_index=False)["er"].mean()
        ch = alt.Chart(by_type).mark_bar(cornerRadiusEnd=2).encode(
            y=alt.Y("type:N", sort="-x", title=None),
            x=alt.X("er:Q", title="Avg engagement %"),
            color=alt.condition(alt.datum.er >= avg, alt.value(AMBER), alt.value(MOCHA)),
            tooltip=[alt.Tooltip("type:N"), alt.Tooltip("er:Q", format=".2f")])
        st.markdown("#### By content type")
        st.altair_chart(chart_cfg(ch, 280), use_container_width=True)
    with c2:
        days = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
        by_day = posts.groupby("day", as_index=False)["er"].mean()
        ch = alt.Chart(by_day).mark_bar(cornerRadiusEnd=2).encode(
            x=alt.X("day:N", sort=days, title=None, axis=alt.Axis(labelAngle=0, labelExpr="slice(datum.label, 0, 3)")),
            y=alt.Y("er:Q", title="Avg engagement %"),
            color=alt.condition(alt.datum.er >= avg, alt.value(AMBER), alt.value(CRIMSON)),
            tooltip=[alt.Tooltip("day:N"), alt.Tooltip("er:Q", format=".2f")])
        st.markdown("#### By day posted")
        st.altair_chart(chart_cfg(ch, 280), use_container_width=True)

    st.markdown("#### Every post over 90 days")
    ch = alt.Chart(posts).mark_circle(opacity=.95).encode(
        x=alt.X("date:T", title=None),
        y=alt.Y("er:Q", title="Engagement %"),
        size=alt.Size("er:Q", legend=None, scale=alt.Scale(range=[40, 420])),
        color=alt.Color("format:N", scale=alt.Scale(domain=["carousel", "reel", "single image"],
                                                    range=[AMBER, GOLD, CRIMSON]),
                        legend=alt.Legend(orient="top", title=None)),
        tooltip=["date:T", "type", "format", "day", alt.Tooltip("er:Q", format=".2f")])
    st.altair_chart(chart_cfg(ch, 260), use_container_width=True)
    st.caption("Resonance was never told these patterns. It found them through memory.")
