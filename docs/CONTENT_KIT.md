# Content kit: article, social post, video

Every team member must submit their own article, social post and video (check the official content
guide for exact challenges, lengths and hashtags). Use these drafts as a starting point and **rewrite
them in your own words, from your own angle**. Identical submissions from teammates look bad.

Suggested angles so each person's piece is different:
- **Person A:** the product and the problem (agencies losing client knowledge)
- **Person B:** the tech: how Hindsight memory differs from RAG
- **Person C:** the build story: what we learned shipping it in one day

---

## Article draft (~600 words)

**Title:** Our AI copywriter remembers every client's "no". Here's how we built it with Hindsight.

Every social media agency has the same invisible problem. The account manager knows Brew & Bloom's
brand manager hates the word "discount". The senior writer knows farmer stories do three times better
than product shots. Someone remembers that moving posts to 6 PM in November tanked engagement. None of
it is written down. When people leave, it leaves with them.

Generic AI writers don't fix this, they make it worse. Every draft starts from zero, so it sounds like
every other coffee brand and repeats mistakes the client already rejected.

At HackwithHyderabad 4.0 we built **Resonance**, a content strategist agent that gives each client
brand its own long-term memory using Hindsight by Vectorize.

**How it works.** Every post the agency publishes, its real engagement numbers, and every piece of
client feedback is retained into that client's Hindsight memory bank. Hindsight doesn't just store
text: it extracts typed facts, links them by entity and time, and then consolidates *observations*,
beliefs like "behind-the-scenes posts get ~3x engagement" or "the client rejects price-led language",
that nobody explicitly wrote down.

Before Resonance writes anything, it runs three recalls: the brief itself, the client's rules and
feedback, and the best and worst performers. The draft comes back with the format, day and time the
evidence supports, and it cites the memories that shaped it. When the client approves or rejects,
that reaction is retained immediately. The next draft is built on it.

**Does it actually learn?** We measured it. We wrote a hidden playbook for our demo client: banned
words, hashtag rules, best days and formats. The agent never sees it. Then we drafted the same briefs
with no memory, with 10 events of memory, with 30, and with everything. The Brand-Fit Score went from
45 to 95.

**What surprised us.** Asking "why did engagement drop in November?" and getting back an answer that
connected a posting-time experiment, a 30% drop and the decision to revert, with citations, was the
moment it stopped feeling like a chatbot. That's Hindsight's reflect operation reasoning over
months of history.

**What's next.** Real Instagram and LinkedIn insights ingestion, a Slack approval flow, and a
"brief a new writer" feature generated from each client's Brand Playbook.

Code: [GitHub link] · Demo: [video link]

---

## LinkedIn post draft

Agencies lose client knowledge every time a writer leaves. 😬

"Don't say discount." "Farmer stories outperform product shots." "Never post on Mondays."

At #HackwithHyderabad 4.0 we built **Resonance**, an AI content strategist that remembers all of it.

🧠 Every client gets its own @Hindsight memory bank (by Vectorize)
📈 It learns from real engagement data AND client feedback
🔁 Reject a draft, and the next one already knows why
📎 Every suggestion cites the memory behind it

Same brief, same model: memory off scored 45/100 on brand fit. Memory on: 95/100.

Demo 👇 [video link]
Code 👇 [GitHub link]

#AIagents #Hindsight #Vectorize #GenAI #MarketingTech #Hackathon

---

## Short video script (60 seconds, vertical)

1. **(0-5s) Hook, face to camera:** "Our AI copywriter remembers every time a client said no."
2. **(5-20s) Screen:** the memory OFF vs ON side-by-side. "Same brief, same model. Left forgets everything. Right remembers three months of posts and feedback."
3. **(20-35s) Screen:** memory panel. "It shows exactly which past feedback shaped the draft."
4. **(35-50s) Screen:** reject, then redraft. "Tell it what the client said, and the next draft already knows."
5. **(50-60s) Face:** "Built with Hindsight at HackwithHyderabad 4.0. Link in the comments."
