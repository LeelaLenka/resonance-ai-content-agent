# 🎯 Resonance

**A content strategist for ad agencies that learns each client's brand voice and what actually performs, powered by [Hindsight](https://hindsight.vectorize.io/) memory.**

> Built for **HackwithHyderabad 4.0**: *AI Agents That Learn Using Hindsight*, Marketing & Content track.

---

## The problem

A social media agency runs 20+ client brands. Everything that matters about each client lives in people's heads and scattered Slack threads:

- *"Ananya hates the word 'discount'."*
- *"Farmer stories do 3× better than product shots."*
- *"Never post on Mondays, it flops."*
- *"We tried 6 PM posting in November and reach dropped 30%."*

When a writer leaves or a new freelancer joins, that knowledge is gone. Generic AI writers make it worse: every draft starts from zero, so it sounds like every other brand and repeats mistakes the client already rejected.

## The solution

Resonance gives every client brand its own **Hindsight memory bank**. It retains every published post, its real engagement numbers and every piece of client feedback. Before writing anything, it recalls what this specific client has taught the agency. After every approval, rejection or result, it retains the outcome. Hindsight consolidates those raw facts into **observations** (learned beliefs) on its own, so the agent's drafts get measurably better over time.

*Illustrative example. Run `scripts/evaluate_learning_curve.py` for measured numbers.*

| Without memory (generic AI) | With Resonance |
|---|---|
| "Introducing our Jaggery Mocha! ☕🔥🎉 Limited time offer! #coffee #sale #new #cafe #hyderabad #yum" | "Anakapalli jaggery meets Araku espresso. ☕ Our roaster Ravi spent 3 weeks getting this one right. What's your winter order? #BrewAndBloom #Hyderabad" |
| Monday, 6 PM, single image | Tuesday, 08:00, carousel |
| Low Brand-Fit | High Brand-Fit |

---

## How Hindsight memory is used

Memory is the whole product, not an add-on. Every feature reads from or writes to Hindsight.

| Hindsight feature | How Resonance uses it |
|---|---|
| **Memory banks** (one per client) | `resonance-brew-and-bloom`, `resonance-kinetic-wear`. Fully isolated: Kinetic Wear's "sale posts are fine" never leaks into Brew & Bloom, which bans price language. |
| **Bank mission / retain mission / observations mission** | Tells Hindsight what to extract from each post (pillar, format, day, time, tone, outcome vs. average) and what beliefs to form (what performs, what the client rejects). |
| **Disposition** (skepticism 4) | So `reflect` doesn't over-trust a single lucky post. |
| **Directives** | Hard agency rules: never invent numbers or client quotes; client rules beat raw engagement data. |
| **`retain`** (world + experience facts) | Onboarding brief, 3 months of posts with metrics, client feedback, and **live** approvals, rejections and results from the app, all with timestamps. |
| **`recall`** (semantic + BM25 + graph + temporal) | Three parallel recalls before each draft: the brief itself, client rules and feedback, and best/worst performers. |
| **Observations** (auto-consolidated) | e.g. *"Behind-the-scenes and origin posts get ~3× engagement"*, *"The client rejects price-led language"*. Shown live in **🧠 What It Learned**. |
| **`reflect`** (agentic loop with citations) | The **🧭 Strategy** page: "Why did engagement drop in November?" gets an answer that cites the 6 PM posting experiment and the client's own note. |
| **Mental model** | A self-refreshing **Brand Playbook** per client, regenerated after consolidation. |
| **Tags** | `post`, `feedback`, `pillar:*`, `format:*`, `stage-N`. `stage-N` tags let us replay "what the agent knew after N events" from one bank for the learning curve. |

### The learning loop

```mermaid
flowchart LR
    A[Brief from account manager] --> B[recall x3<br/>brief / client rules / performance]
    B --> C[LLM drafts post<br/>+ format, day, time<br/>+ cites memories used]
    C --> D{Client}
    D -- approve / reject + note --> E[retain experience fact]
    C --> F[Published post] --> G[Real metrics] --> E
    E --> H[(Hindsight bank<br/>per client)]
    H -- consolidation --> I[Observations<br/>Brand Playbook]
    I --> B
    H --> J[reflect: strategy Q&A with citations]
```

---

## Proof it learns: the learning curve

`scripts/evaluate_learning_curve.py` drafts posts for the same briefs at different memory stages: **no memory → after 10 events → after 30 events → all events → all events + learned observations**.

**Measured result (Brew & Bloom, 3 briefs per stage):**

| Memory | No memory | After 10 events | After 30 events | All 73 events | All + learned observations |
|---|---|---|---|---|---|
| Mean Brand-Fit | **45** | 68 | 79 | 79 | **95** |

**+50 points from memory alone.** Same briefs, same model.

Every draft is scored by a deterministic **Brand-Fit Score** (`resonance/scoring.py`) against the client's **hidden playbook**: banned words, hashtag rules, caption length, closing question, brand signals, best format, day and time. **The agent never sees this playbook.** It can only score well by learning it from memory. The chart is shown in the app under **🧠 What It Learned**.

---

## Features

| Page | What it does |
|---|---|
| ✍️ **Draft Studio** | Same brief, same model: **memory OFF vs ON side by side**, with Brand-Fit scores and the exact memories that shaped the draft. |
| 🔁 **Feedback Loop** | Approve or reject with the client's words, or log real post metrics. They are retained instantly. **Redraft** and watch the score change. |
| 🛡️ **Voice Check** | Paste any freelancer's caption. Resonance flags every off-brand issue *with the memory that proves it* and rewrites it. |
| 🧭 **Strategy** | Hindsight `reflect` over months of history: next week's plan, why engagement dropped, what to stop doing. |
| 🧠 **What It Learned** | Learning-curve chart, live session scores, auto-consolidated observations, the Brand Playbook mental model. |
| 🏢 **Agency View** | All clients, their memory sizes and learned beliefs, each in its own bank. |

---

## Quick start

```bash
git clone https://github.com/<your-username>/resonance-ai-content-agent.git
cd resonance-ai-content-agent
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env        # then paste your HINDSIGHT_API_KEY and GROQ_API_KEY

python scripts/check_setup.py          # verifies both APIs respond
python scripts/seed_memory.py          # loads both brands into Hindsight (a few minutes)
python scripts/evaluate_learning_curve.py --brand brew-and-bloom   # optional: learning-curve chart
streamlit run app.py
```

- **Hindsight Cloud:** sign up at [ui.hindsight.vectorize.io](https://ui.hindsight.vectorize.io), create an API key on the *Connect* page. The open-source server works too: set `HINDSIGHT_BASE_URL=http://localhost:8888`.
- **LLM:** [Groq](https://groq.com/). Default `openai/gpt-oss-120b`, automatic fallback to `qwen/qwen3-32b`.

---

## Data

`data/generate_data.py` creates realistic synthetic data for two fictional clients:

- **Brew & Bloom Coffee Co.** (Hyderabad specialty roaster, 3 cafés): 60 Instagram posts over 90 days with reach, likes, comments, shares and saves, plus 13 dated client and agency notes. It has hidden patterns to discover: behind-the-scenes and origin posts get ~3× engagement, promo posts flop, Monday posts underperform, and a **6 PM posting-time experiment in November cut engagement ~30%**.
- **Kinetic Wear** (Bengaluru D2C activewear): 24 posts and opposite rules (sale posts *work*, evening reels win). This proves per-client isolation.

All brands, people and numbers are fictional.

---

## Engineering notes

```
resonance/
  config.py      env-driven settings
  llm.py         Groq wrapper: retries with backoff, model fallback, robust JSON extraction (<think>, fences, prose)
  memory.py      Hindsight bank per brand: mission, directives, retain, multi-recall, reflect, observations,
                 mental model; LocalMemory offline fallback
  agent.py       ContentAgent: draft (memory on/off), voice check, feedback + performance retention, strategy
  scoring.py     deterministic Brand-Fit Score vs. hidden playbook
app.py           Streamlit UI
scripts/         check_setup, seed_memory, evaluate_learning_curve
data/            synthetic data generator + generated brand datasets
tests/           offline tests with fake LLM + fake Hindsight client (no keys needed)
```

**Edge cases handled**

- Groq rate limits or errors: retries with backoff, then fallback model. JSON-mode rejections are retried without JSON mode. Bad API keys fail fast with a clear message.
- Models that wrap JSON in `<think>` blocks, markdown fences or prose: tolerant extractor.
- Hallucinated memory citations (e.g. `M99`): ignored. Only real recalled memories are shown as evidence.
- Hindsight unreachable: the app falls back to local keyword memory and shows a warning banner instead of crashing.
- Empty bank, missing observations or mental model not ready yet: friendly empty states.

```bash
pytest -q    # 15 offline tests
```

---

## Business case

- **Who pays:** social media and creative agencies (and in-house brand teams running several sub-brands).
- **Price:** $49 per client brand per month. An agency with 20 clients pays ~$1k/month, which is cheaper than one hour of senior-strategist time per client per month.
- **Why it sticks:** the memory compounds. After 3 months, a client's bank holds knowledge no new hire or generic AI tool has. Switching away means losing it.
- **Next steps:** Instagram / LinkedIn Insights API ingestion, Slack approval flow, multi-channel (LinkedIn, X, email), and an "onboard a new writer" briefing generated from the Brand Playbook.

---

## Team

| Name | Contribution |
|---|---|
| Lenka Leela Krishna Sai Bharat | Team lead. Agent architecture, Hindsight integration, Streamlit app, demo |
| Gaddam Snehith Raj | Memory design: bank missions, directives, retain/recall/reflect flow |
| Harshini Senisetty | Evaluation: Brand-Fit scoring and learning-curve experiment |
| Mylavarapu L Siva Jyothi Likhitha Ganga | UI/UX: visual design, colour system, charts, demo flow |
| Sazida Velluri | Data: synthetic brand datasets, client feedback and hidden performance patterns |
| Uppu Rohini | Product and business case: agency research, pricing, pitch and documentation |

Built with Hindsight by Vectorize, Groq and Streamlit. Development environment includes Band AI desktop, as required by the hackathon.
