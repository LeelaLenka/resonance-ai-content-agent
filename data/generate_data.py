"""Generate realistic synthetic marketing data for Resonance demo brands.

Each brand gets:
  * an onboarding brief (what the agency knows on day 1 -> stored in memory)
  * ~3 months of published posts with engagement metrics
  * dated client feedback notes
  * a hidden "ground truth" playbook that is NEVER given to the agent.
    It is only used by the evaluator to score how on-brand a draft is,
    so we can measure whether memory makes the agent better.

The data has deliberate, discoverable patterns (e.g. behind-the-scenes posts
get ~3x engagement, Monday posts flop, a posting-time experiment in November
hurt reach) so the agent has something real to learn.

Usage:
    python data/generate_data.py                # end date = today
    python data/generate_data.py --end 2026-12-18
"""

from __future__ import annotations

import argparse
import json
import math
import random
from datetime import date, datetime, timedelta
from pathlib import Path

OUT_DIR = Path(__file__).parent / "brands"

# --------------------------------------------------------------------------
# Brand 1: Brew & Bloom Coffee Co. (fictional, Hyderabad)
# --------------------------------------------------------------------------
BREW = {
    "id": "brew-and-bloom",
    "name": "Brew & Bloom Coffee Co.",
    "industry": "Specialty coffee roaster + 3 cafés",
    "city": "Hyderabad",
    "followers_start": 18400,
    "client_contact": "Ananya Rao (Brand Manager)",
    "onboarding_brief": [
        "Brew & Bloom Coffee Co. is a specialty coffee roaster in Hyderabad with three cafés: Jubilee Hills, Gachibowli and Banjara Hills.",
        "Brew & Bloom sources single-origin beans from Araku Valley (Andhra Pradesh) and Chikmagalur (Karnataka) and roasts in small batches at its Kondapur roastery.",
        "Brew & Bloom's main Instagram audience is young professionals aged 22-35 in Hyderabad, many working in the HITEC City / Gachibowli IT corridor.",
        "Brew & Bloom's client contact at the agency is Ananya Rao, Brand Manager. She approves every post before it goes live.",
        "Brew & Bloom's stated brand values are craft, warmth and community. Signature drinks: Araku Cold Brew, Filter Kaapi Tonic, Bloom Latte (rose + cardamom).",
        "Brew & Bloom's primary channel is Instagram; the agency posts 4-5 times a week.",
    ],
    # Things the agent should DISCOVER. Only the evaluator sees this.
    "ground_truth": {
        "voice": "Warm, playful, sensory; talks like a friendly barista, never corporate. Short punchy hook line (under 12 words). 1-2 emoji max.",
        "rules": [
            "Never use the words 'cheap', 'discount', 'sale', 'offer' or 'deal' - client sells on craft, not price.",
            "Maximum 3 hashtags, and #BrewAndBloom must always be one of them.",
            "Caption body under 60 words.",
            "End with a question to the audience (drives comments).",
            "Mention origin (Araku / Chikmagalur), farmers or the roasting process when possible.",
        ],
        "performance": [
            "Behind-the-scenes / origin / farmer stories get roughly 3x the engagement of product posts.",
            "Carousels outperform single images; reels are second.",
            "Tuesday and Thursday mornings (7-9 AM) are the best slots; Monday posts consistently flop.",
            "Promotional / price-led posts perform worst and the client dislikes them.",
            "Local Hyderabad references (IT-corridor commute, monsoon, Irani chai rivalry) lift engagement.",
        ],
        "banned_words": ["cheap", "discount", "sale", "offer", "deal", "buy now", "limited time"],
        "required_hashtag": "#BrewAndBloom",
        "max_hashtags": 3,
        "max_words": 60,
        "max_emoji": 2,
        "best_pillars": ["behind_the_scenes", "origin_story"],
        "best_formats": ["carousel", "reel"],
        "best_days": ["Tuesday", "Thursday"],
        "worst_days": ["Monday"],
        "best_hours": [7, 9],
        "ends_with_question": True,
        "required_phrase": None,
        "signal_keywords": ["araku", "chikmagalur", "roast", "farmer", "harvest", "origin", "estate", "kondapur", "barista", "hitec", "gachibowli", "jubilee", "banjara", "hyderabad"],
    },
    "pillar_mult": {
        "behind_the_scenes": 3.0, "origin_story": 2.8, "education": 1.6,
        "community": 1.4, "humor": 1.3, "product": 1.0, "promo": 0.5,
    },
    "pillar_weights": {
        "behind_the_scenes": 2, "origin_story": 1.5, "education": 2, "community": 1.5,
        "humor": 1, "product": 3, "promo": 2,
    },
    "format_mult": {"carousel": 1.35, "reel": 1.2, "single_image": 0.8},
    "day_mult": {"Monday": 0.6, "Tuesday": 1.25, "Wednesday": 1.0, "Thursday": 1.25,
                 "Friday": 0.95, "Saturday": 1.05, "Sunday": 0.9},
    "base_er": 0.021,
}

BREW_CAPTIONS = {
    "behind_the_scenes": [
        "5 AM at the Kondapur roastery. 🔥\nBatch #214 of Araku Cold Brew beans just hit second crack - that tiny snap is our favourite sound in the world.\nWhat's the first sound of your morning?",
        "Ever wondered what 12 kg of green beans looks like before the roast?\nSwipe to watch Ravi turn Chikmagalur greens into the beans in your cup. ☕\nWhich roast level are you - light, medium or dark?",
        "Cupping Tuesday at the roastery.\nSix new lots, three tasters, one very serious slurping contest.\nWhich tasting note should we chase next: berry, chocolate or jaggery?",
        "Our head roaster Ravi has one rule: taste every batch. Yes, every batch.\nThat's ~40 cups before breakfast. 😅\nWhat's your coffee limit?",
        "Behind the counter at Jubilee Hills: how we dial in espresso every morning before doors open.\nGrind, weigh, pull, taste, repeat.\nWant a full dial-in tutorial reel?",
    ],
    "origin_story": [
        "Meet Lakshmi garu, who has grown coffee in Araku Valley for 22 years. 🌿\nEvery bag of our Araku Cold Brew beans starts on her hillside.\nWhat would you ask her if you could visit?",
        "From Araku's misty slopes to your Gachibowli desk.\nThis harvest season we visited 4 farms, met 31 growers and tasted 60 lots.\nSwipe for the journey - which photo is your favourite?",
        "Chikmagalur, 1,100 m above sea level. The shade trees here are older than our roastery.\nThat's why this lot tastes like dark chocolate and cardamom.\nHave you ever been to a coffee estate?",
        "Why single-origin? Because coffee from one hillside tastes like that hillside.\nOur Araku lot: honey, orange peel, a little spice.\nWhat does your morning cup taste like?",
    ],
    "education": [
        "3 mistakes that make your home filter coffee bitter:\n1. Water too hot\n2. Grind too fine\n3. Stale beans\nSave this for your next brew. Which one were you guilty of?",
        "Cold brew vs iced coffee - not the same thing!\nCold brew steeps 18 hours in cold water. Iced coffee is hot coffee, cooled.\nTeam cold brew or team iced?",
        "How to read a coffee bag label in 30 seconds: origin, altitude, process, roast date.\nRoast date matters most - best within 4 weeks.\nWhat do you check first?",
        "Washed vs natural process, explained with two cups and zero jargon.\nSwipe to taste the difference with your eyes. ☕\nWhich would you try?",
    ],
    "community": [
        "This is Priya, who has ordered a Bloom Latte at Gachibowli every working day for a year. 🌸\nPriya, your next one's on us.\nTag your coffee buddy below!",
        "Your desk setups, your cups, your mornings. We reshared our favourite #BrewAndBloom moments from this week.\nWho should we feature next?",
        "Open mic night at Banjara Hills was full of poetry, guitars and 140 cups of Filter Kaapi Tonic.\nThank you, Hyderabad. 💛\nSee you next month?",
        "Monsoon in Hyderabad = a full café and foggy windows.\nThanks for sheltering with us this week.\nWhat's your rainy-day order?",
    ],
    "humor": [
        "HITEC City traffic: 45 minutes.\nYour Araku Cold Brew: still cold when you reach. ☕\nPriorities sorted. What's your commute drink?",
        "Irani chai and filter coffee walk into a café...\nWe're not picking sides. (We're picking filter coffee.) 😄\nChai or kaapi - settle this in the comments.",
        "Me: I'll just have one coffee today.\nAlso me at 4 PM: one Filter Kaapi Tonic, please.\nHow many is 'just one' for you?",
    ],
    "product": [
        "Introducing the Bloom Latte: espresso, steamed milk, rose and cardamom. Available at all three cafés.\n#BrewAndBloom #Coffee #Hyderabad #Latte #CafeLife #CoffeeLovers",
        "New on the menu: Filter Kaapi Tonic. Bright, fizzy, refreshing. Try it today at Jubilee Hills, Gachibowli and Banjara Hills.\n#BrewAndBloom #NewMenu #Coffee #Hyderabad #Tonic",
        "Our Araku Cold Brew is now available in 1-litre bottles for home and office.\nOrder in-store or on our website.\n#BrewAndBloom #ColdBrew #Coffee #Hyderabad #Office",
        "Fresh Chikmagalur Dark Roast beans are back in stock. 250 g and 500 g packs.\n#BrewAndBloom #CoffeeBeans #Hyderabad #Coffee",
        "Seasonal special: Jaggery Mocha, made with organic jaggery from Anakapalli.\nAvailable for a limited time.\n#BrewAndBloom #Seasonal #Coffee #Hyderabad",
    ],
    "promo": [
        "WEEKEND SALE! 20% discount on all bean bags. Buy now, limited time offer!\n#BrewAndBloom #Sale #Discount #Coffee #Hyderabad #Deal",
        "Monday deal: buy 1 cold brew get 1 free! Cheap coffee to start your week.\n#BrewAndBloom #Offer #BOGO #Coffee #Hyderabad",
        "Flat 15% off on Bloom Latte this week only. Don't miss this offer!\n#BrewAndBloom #Discount #Coffee #Offer",
        "Festive offer: Diwali gift boxes at a special discount price. Grab yours now!\n#BrewAndBloom #DiwaliSale #Gifts #Coffee #Deal",
    ],
}

BREW_FEEDBACK = [
    (6, "rejected", "Ananya Rao (client) rejected the 'WEEKEND SALE' post draft: 'We never lead with price. Words like sale, discount, cheap, deal make us look like a chain. Sell the craft, not the price.'"),
    (10, "approved", "Ananya Rao (client) loved the Kondapur roastery 5 AM post: 'This is exactly us. More behind-the-scenes content like this please.'"),
    (17, "rejected", "Ananya Rao (client) sent back a product caption: 'Too many hashtags. Max 3, and #BrewAndBloom must always be one of them. Six hashtags looks desperate.'"),
    (24, "approved", "Ananya Rao (client) approved the Lakshmi garu Araku farmer story and said: 'Farmer and origin stories are our heart. Our community responds to the people behind the coffee.'"),
    (30, "rejected", "Ananya Rao (client) rejected a long educational caption: 'Keep Instagram captions under 60 words. People are scrolling on their commute.'"),
    (37, "note", "Ananya Rao (client) said in the monthly review: 'The posts ending with a question got way more comments. Let's always end with a question to our followers.'"),
    (44, "rejected", "Ananya Rao (client) rejected a draft that said 'Our premium beverages deliver an exceptional experience': 'This sounds like a corporate press release. We talk like a friendly barista, warm and playful.'"),
    (51, "note", "Agency decision: starting this week we are testing moving posts from 8 AM to 6 PM to catch the evening commute crowd."),
    (58, "note", "Ananya Rao (client) in the weekly sync: 'Engagement dipped the last two weeks. Reach is down. What changed?'"),
    (65, "note", "Agency decision: the 6 PM posting-time test is over. Engagement fell about 30% during the test, so we are moving back to 7-9 AM morning slots."),
    (70, "approved", "Ananya Rao (client) approved the HITEC City traffic cold brew post: 'Local Hyderabad humour works! The IT corridor crowd loves seeing their commute in our posts.'"),
    (78, "rejected", "Ananya Rao (client) rejected a caption with 5 emoji: 'One or two emoji is charming, five is noise.'"),
    (84, "note", "Ananya Rao (client) in the quarterly review: 'Monday posts never seem to land. Can we stop posting on Mondays and put more energy into Tuesday and Thursday?'"),
]

# --------------------------------------------------------------------------
# Brand 2: Kinetic Wear (fictional D2C activewear, Bengaluru) - lighter data
# --------------------------------------------------------------------------
KINETIC = {
    "id": "kinetic-wear",
    "name": "Kinetic Wear",
    "industry": "D2C activewear brand",
    "city": "Bengaluru",
    "followers_start": 42100,
    "client_contact": "Rohan Mehta (Head of Growth)",
    "onboarding_brief": [
        "Kinetic Wear is a direct-to-consumer activewear brand from Bengaluru selling running and gym apparel online.",
        "Kinetic Wear's audience is urban runners and gym-goers aged 20-35 across Bengaluru, Mumbai and Delhi.",
        "Kinetic Wear's client contact is Rohan Mehta, Head of Growth, who cares mostly about link clicks to the online store.",
        "Kinetic Wear's hero products are the AeroRun tee, FlexCore leggings and the StrideLite running shorts.",
    ],
    "ground_truth": {
        "voice": "Energetic, motivational, direct. Second person ('you'). Numbers and challenges. Bold, never fluffy.",
        "rules": [
            "Always include a clear call to action to shop via link in bio.",
            "Reels with athlete stories perform best.",
            "Evenings 7-9 PM are the best posting time.",
            "Price drops and sale posts are acceptable and drive clicks for this brand.",
            "Up to 5 hashtags, #MoveKinetic always included.",
        ],
        "performance": [
            "Reels outperform everything else by about 2x.",
            "Athlete / customer transformation stories get the most saves.",
            "Weekend posts underperform.",
        ],
        "banned_words": ["lazy", "fat"],
        "required_hashtag": "#MoveKinetic",
        "max_hashtags": 5,
        "max_words": 80,
        "max_emoji": 4,
        "best_pillars": ["athlete_story", "challenge"],
        "best_formats": ["reel"],
        "best_days": ["Tuesday", "Wednesday", "Thursday"],
        "worst_days": ["Saturday", "Sunday"],
        "best_hours": [19, 21],
        "ends_with_question": False,
        "required_phrase": "link in bio",
        "signal_keywords": ["km", "reps", "challenge", "run", "you", "your", "minutes", "days"],
    },
    "pillar_mult": {"athlete_story": 2.4, "challenge": 2.0, "product": 1.0, "promo": 1.3, "education": 1.2},
    "pillar_weights": {"athlete_story": 1.5, "challenge": 1.5, "product": 2, "promo": 1.5, "education": 1},
    "format_mult": {"carousel": 1.0, "reel": 2.0, "single_image": 0.7},
    "day_mult": {"Monday": 1.0, "Tuesday": 1.15, "Wednesday": 1.15, "Thursday": 1.15,
                 "Friday": 0.95, "Saturday": 0.65, "Sunday": 0.65},
    "base_er": 0.017,
}

KINETIC_CAPTIONS = {
    "athlete_story": [
        "6 months ago Sneha couldn't run 2 km. Last Sunday she finished the TCS World 10K in 58 minutes. 🔥 Her kit: AeroRun tee + StrideLite shorts. Your turn. Shop via link in bio. #MoveKinetic #Running #Bengaluru",
        "Arjun trains at 5 AM before his 9-hour shift. No excuses, just reps. 💪 FlexCore keeps up. Link in bio. #MoveKinetic #GymLife",
    ],
    "challenge": [
        "30-day 5K challenge starts Monday. Run 3x a week, log it, tag us. Finishers get early access to our new drop. You in? #MoveKinetic #30DayChallenge",
        "100 squats a day for 7 days. Who's starting today? 🏋️ Drop a 💯 if you're in. #MoveKinetic #Challenge",
    ],
    "product": [
        "The AeroRun tee: 120 g, sweat-wicking, zero chafe. Built for Bengaluru humidity. Shop via link in bio. #MoveKinetic #Running",
        "FlexCore leggings now in 3 new colours. Squat-proof. Pocket-ready. Link in bio. #MoveKinetic #Activewear",
    ],
    "promo": [
        "End of season sale: up to 40% off StrideLite shorts. 48 hours only. Link in bio. #MoveKinetic #Sale",
        "Price drop alert: AeroRun tee now Rs 999. Link in bio. #MoveKinetic #Deal",
    ],
    "education": [
        "How to pick running shorts: liner or no liner, 5\" or 7\", pockets. Save this. #MoveKinetic #RunningTips",
        "Stretch for 5 minutes after every run. Here's the routine our coaches swear by. #MoveKinetic",
    ],
}

KINETIC_FEEDBACK = [
    (8, "note", "Rohan Mehta (client): 'Every post needs a link-in-bio call to action. Clicks are the KPI.'"),
    (20, "approved", "Rohan Mehta (client) loved the Sneha 10K athlete reel: 'Real athlete stories sell better than product shots.'"),
    (35, "note", "Rohan Mehta (client): 'Sale posts are fine for us, they drive clicks. Don't shy away from price.'"),
    (50, "note", "Rohan Mehta (client): 'Weekend posts are dead. Focus on weekday evenings 7-9 PM.'"),
]

DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]


def _pick_weighted(rng: random.Random, weights: dict[str, float]) -> str:
    keys = list(weights)
    return rng.choices(keys, weights=[weights[k] for k in keys])[0]


def build_brand(spec: dict, captions: dict, feedback: list, end: date, n_posts: int, seed: int,
                posting_hours: tuple[int, ...], experiment: bool) -> dict:
    rng = random.Random(seed)
    start = end - timedelta(days=90)
    gt = spec["ground_truth"]

    # Spread posts over the 90 days
    post_days = sorted(rng.sample(range(1, 90), n_posts))
    posts = []
    followers = spec["followers_start"]
    exp_start, exp_end = 51, 65  # posting-time experiment window (days since start)
    used = {k: 0 for k in captions}
    for i, d in enumerate(post_days, 1):
        day = start + timedelta(days=d)
        pillar = _pick_weighted(rng, spec["pillar_weights"])
        # cycle through caption variants deterministically
        variants = captions[pillar]
        text = variants[used[pillar] % len(variants)]
        used[pillar] += 1
        fmt = rng.choices(["carousel", "reel", "single_image"], weights=[3, 2, 3])[0]
        if pillar in ("product", "promo") and rng.random() < 0.6:
            fmt = "single_image"
        hour = rng.choice(posting_hours)
        in_experiment = experiment and exp_start <= d < exp_end
        if in_experiment:
            hour = 18
        dayname = DAYS[day.weekday()]

        mult = spec["pillar_mult"][pillar] * spec["format_mult"][fmt] * spec["day_mult"][dayname]
        if experiment:
            mult *= 1.15 if 7 <= hour <= 9 else 0.95
            if in_experiment:
                mult *= 0.7
        else:
            mult *= 1.2 if 19 <= hour <= 21 else 0.9
        n_tags = text.count("#")
        if n_tags > gt["max_hashtags"]:
            mult *= 0.85
        has_q = text.strip().endswith("?") or "?" in text.split("\n")[-1]
        er = spec["base_er"] * mult * math.exp(rng.gauss(0, 0.18))
        followers += rng.randint(15, 70)
        reach = int(followers * rng.uniform(0.35, 0.55) * (0.75 if in_experiment else 1.0) * min(1.8, 0.7 + mult / 2))
        engagements = int(reach * er)
        comments = int(engagements * (0.14 if has_q else 0.06))
        shares = int(engagements * rng.uniform(0.06, 0.12))
        saves = int(engagements * (0.18 if pillar in ("education", "behind_the_scenes", "origin_story", "athlete_story") else 0.07))
        likes = max(0, engagements - comments - shares - saves)
        posts.append({
            "post_id": f"{spec['id'][:3].upper()}-{i:03d}",
            "date": day.isoformat(),
            "day_of_week": dayname,
            "time": f"{hour:02d}:{rng.choice(['00', '15', '30', '45'])}",
            "pillar": pillar,
            "format": fmt,
            "caption": text,
            "metrics": {
                "reach": reach, "likes": likes, "comments": comments, "shares": shares, "saves": saves,
                "engagement_rate_pct": round(100 * (likes + comments + shares + saves) / max(reach, 1), 2),
            },
            "followers_at_post": followers,
        })

    fb = [{
        "date": (start + timedelta(days=d)).isoformat(),
        "kind": kind,
        "note": note,
    } for d, kind, note in feedback]

    return {
        "brand": {k: spec[k] for k in ("id", "name", "industry", "city", "client_contact")},
        "onboarding_brief": spec["onboarding_brief"],
        "ground_truth": gt,
        "posts": posts,
        "feedback": fb,
        "period": {"start": start.isoformat(), "end": end.isoformat()},
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--end", default=None, help="Last day of the data (YYYY-MM-DD). Default: today")
    args = ap.parse_args()
    end = date.fromisoformat(args.end) if args.end else date.today()

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    brew = build_brand(BREW, BREW_CAPTIONS, BREW_FEEDBACK, end, n_posts=60, seed=42,
                       posting_hours=(7, 8, 8, 9, 12, 20), experiment=True)
    kinetic = build_brand(KINETIC, KINETIC_CAPTIONS, KINETIC_FEEDBACK, end, n_posts=24, seed=7,
                          posting_hours=(7, 13, 19, 20, 21), experiment=False)
    for b in (brew, kinetic):
        path = OUT_DIR / f"{b['brand']['id']}.json"
        path.write_text(json.dumps(b, indent=2, ensure_ascii=False), encoding="utf-8")
        print(f"wrote {path} ({len(b['posts'])} posts, {len(b['feedback'])} feedback notes)")


if __name__ == "__main__":
    main()
