"""Seeded generator for the fictional Veridia dataset.

Everything here is invented: the country, outlets, influencers, accounts and claims.
The same seed always produces the same graph, so judges see exactly what the demo shows.
"""
import random
from datetime import datetime, timedelta

from .embed import embed

SEED = 42
T0 = datetime(2026, 11, 2, 7, 30)  # day the hero narrative first appears

TECHNIQUES = {
    "loaded-language": ("Loaded Language", "Words with strong emotional charge used to sway the reader."),
    "name-calling": ("Name Calling", "Labelling an opponent instead of addressing an argument."),
    "appeal-to-fear": ("Appeal to Fear", "Building support by inducing anxiety or panic."),
    "flag-waving": ("Flag-Waving", "Playing on national pride to justify a claim."),
    "doubt": ("Doubt", "Questioning the credibility of someone without evidence."),
    "exaggeration": ("Exaggeration", "Making something seem far bigger or worse than it is."),
    "bandwagon": ("Bandwagon", "Claiming everyone already believes it."),
    "causal-oversimplification": ("Causal Oversimplification", "Pinning a complex issue on a single cause."),
}

PHRASES = {
    "loaded-language": ["This is a disgraceful betrayal.", "A sinister scheme is unfolding in plain sight.",
                        "It is an outrageous scandal."],
    "name-calling": ["The so-called experts are traitors in lab coats.", "These puppet officials answer to someone else.",
                     "The paid shills will deny everything."],
    "appeal-to-fear": ["Our children are in danger right now.", "If we do nothing, our families will pay the price.",
                       "Every day we wait puts lives at risk."],
    "flag-waving": ["Every true Veridian must stand up for the homeland.", "Real patriots will not stay silent.",
                    "Veridia deserves better than this."],
    "doubt": ["Why will no one answer the questions?", "Who really benefits from this?",
              "Questions are being raised about what officials knew."],
    "exaggeration": ["This is the biggest cover-up in our history.", "Nothing this shocking has ever happened here."],
    "bandwagon": ["Thousands of people are now saying the same thing.", "More and more residents are asking about this."],
    "causal-oversimplification": ["That is the only reason it happened.", "It all comes down to one decision."],
}

NARRATIVES = [
    {
        "id": "fluoride-plot",
        "summary": "The new water-fluoride law is a foreign plot to weaken Veridian children.",
        "topic": "health",
        "claims": [
            "The new water fluoride law is a foreign plot to weaken Veridian children.",
            "Foreign interests wrote the fluoride law so our kids grow up weak.",
            "Fluoride in the tap water is a plan from abroad to harm the children of Veridia.",
            "They are adding fluoride to water to make Veridian children weaker, and it was planned overseas.",
            "The fluoride bill was pushed by foreign powers to poison the next generation of Veridia.",
            "A foreign plot is behind the fluoride law and the target is our children.",
        ],
        "titles": ["Fluoride law: a foreign plot?", "What they won't tell you about the fluoride law",
                   "Foreign hands behind fluoride bill", "Parents alarmed over fluoride law",
                   "Fluoride and our children", "The fluoride question"],
        "factcheck": ("fc-fluoride", "No, the fluoride law was not written by a foreign government",
                      "The law was drafted by Veridia's own Health Committee after a public consultation. "
                      "Fluoride at the legal level is not linked to weaker children.", "fact-checkers-day"),
        "exposed": ["Riverside Parents", "Northern Farmers", "Retirees Coast", "Capital Students",
                    "Tech Workers", "Diaspora Abroad", "Faith Circle East", "Football Fans United"],
        "reached": ["Capital Students", "Tech Workers", "Diaspora Abroad", "Faith Circle East",
                    "Football Fans United"],
    },
    {
        "id": "grain-hoax",
        "summary": "The grain shortage is fake, staged by the Agriculture Ministry to justify imports.",
        "topic": "economy",
        "claims": [
            "The grain shortage is fake, staged by the Ministry to justify imports.",
            "Warehouses are full; the Ministry invented the grain crisis to bring in foreign grain.",
            "There is no real wheat shortage, officials made the grain crisis up so importers get rich.",
            "The so-called grain crisis was manufactured by the Agriculture Ministry.",
            "Farmers know the grain shortage is staged so the Ministry can import grain.",
        ],
        "titles": ["The grain shortage that isn't", "Full warehouses, empty shelves?", "Who profits from the grain crisis",
                   "Farmers question grain shortage", "Grain imports under scrutiny"],
        "factcheck": ("fc-grain", "The grain shortage is real, harvest data shows",
                      "Harvest records show a 31% drop after the spring floods. Warehouse photos shared online "
                      "were taken in 2023.", ""),
        "exposed": ["Northern Farmers", "Retirees Coast", "Riverside Parents", "Faith Circle East",
                    "Football Fans United"],
        "reached": ["Faith Circle East", "Football Fans United"],
    },
    {
        "id": "preloaded-machines",
        "summary": "Voting machines in the north were pre-loaded with results before the polls opened.",
        "topic": "elections",
        "claims": [
            "Voting machines in the north were pre-loaded with results before polls opened.",
            "Northern ballot machines already had the winner programmed in before voting.",
            "The election in the north was decided by machines loaded with results before voting began.",
            "Results were stored on the voting machines in northern districts ahead of time.",
        ],
        "titles": ["Northern machines: decided in advance?", "Questions over northern voting machines",
                   "Pre-loaded results claim spreads", "The machines knew the winner"],
        "factcheck": ("fc-machines", "Northern voting machines were not pre-loaded with results",
                      "Election observers sealed and tested every machine on camera before polls opened. "
                      "Paper audits matched the machine counts.", ""),
        "exposed": ["Northern Farmers", "Retirees Coast", "Capital Students", "Tech Workers"],
        "reached": ["Capital Students", "Tech Workers", "Retirees Coast"],
    },
]

SOURCES = {
    "anonymous": ["TruthDrop (anonymous blog)", "wakeup77 (paste site)", "VeriLeaks forum thread",
                  "The Quiet Room (throwaway newsletter)", "ClearWater (burner channel)", "Insider Notes (anonymous blog)"],
    "fringe": ["Veridia Patriot Daily", "The Unfiltered Wire", "Real Veridia News", "Liberty Ledger",
               "Northstar Report", "Daily Sentinel Online", "Free Voice Veridia", "The Awake Times",
               "People's Bulletin", "Open Eyes Media", "Heartland Herald Web", "Signal Fire News",
               "True North Courier", "Citizen Watch Veridia"],
    "influencer": ["@coach_aldo", "@mama_rina", "@drbram_wellness", "@veridia_unfiltered", "@farmer_jono",
                   "@pastor_eli", "@techbro_kai", "@nana_cooks", "@striker_9", "@studentvoice"],
    "mainstream": ["Veridia National Broadcaster", "The Capital Times", "Morning Post Veridia",
                   "Channel 7 Veridia", "Coastal Gazette", "Northern Chronicle"],
    "factcheck": ["CheckVeridia", "FactLine", "Truth Desk", "VeriCheck Collective"],
}
FOLLOWERS = {"anonymous": (50, 900), "fringe": (2_000, 60_000), "influencer": (60_000, 900_000),
             "mainstream": (400_000, 3_000_000), "factcheck": (8_000, 120_000)}

COMMUNITIES = [
    ("riverside-parents", "Riverside Parents", "Riverside"),
    ("northern-farmers", "Northern Farmers", "North"),
    ("retirees-coast", "Retirees Coast", "Coast"),
    ("capital-students", "Capital Students", "Capital"),
    ("tech-workers", "Tech Workers", "Capital"),
    ("diaspora-abroad", "Diaspora Abroad", "Abroad"),
    ("faith-circle-east", "Faith Circle East", "East"),
    ("football-fans", "Football Fans United", "Nationwide"),
]

NOISE = [
    ("Heavy rain expected along the coast this weekend", "Forecasters expect heavy rain and strong wind along the coast from Friday."),
    ("Capital derby ends in a late draw", "A stoppage-time header earned the visitors a 2-2 draw in the capital derby."),
    ("Five quick dinners with rice and greens", "Simple weeknight recipes using rice, garlic and fresh greens."),
    ("New bridge opens to traffic in the east", "The long-awaited river bridge opened to cars and cyclists on Monday."),
    ("Lantern festival returns to the old town", "Thousands gathered for the lantern festival after a two-year break."),
    ("Local startup launches solar charger", "A Capital startup unveiled a foldable solar phone charger for hikers."),
    ("School robotics team heads to finals", "Students from Riverside qualified for the national robotics finals."),
    ("Train timetable changes next month", "Weekend trains between the coast and the capital will run every 30 minutes."),
    ("Coffee prices climb at the market", "Market traders report higher coffee bean prices after a weak harvest abroad."),
    ("Museum adds night openings", "The national museum will open until 10pm every Thursday this winter."),
]

HANDLE_A = ["sun", "river", "blue", "kopi", "north", "lucky", "quiet", "happy", "green", "night", "star", "rain",
            "east", "salt", "iron", "rice", "bamboo", "coral", "maple", "storm"]
HANDLE_B = ["walker", "mom", "dad", "fan", "rider", "cook", "teacher", "student", "farmer", "dev", "nurse",
            "reader", "runner", "baker", "fisher", "driver", "artist", "gamer"]


def _iso(dt: datetime) -> str:
    return dt.strftime("%Y-%m-%dT%H:%M:%S")


def build_dataset(seed: int = SEED) -> dict:
    rng = random.Random(seed)
    ds = {k: [] for k in ("sources", "posts", "narratives", "techniques", "communities", "accounts",
                          "factchecks", "published", "cites", "expresses", "uses", "member_of",
                          "shared", "shared_fc", "amplified", "debunks", "fc_published")}

    for tid, (name, desc) in TECHNIQUES.items():
        ds["techniques"].append({"id": tid, "name": name, "description": desc})

    src_by_type = {}
    n = 0
    for stype, names in SOURCES.items():
        for name in names:
            n += 1
            lo, hi = FOLLOWERS[stype]
            s = {"id": f"src-{n:02d}", "name": name, "type": stype, "followers": rng.randint(lo, hi)}
            ds["sources"].append(s)
            src_by_type.setdefault(stype, []).append(s)

    for cid, name, region in COMMUNITIES:
        ds["communities"].append({"id": cid, "name": name, "region": region})
    comm_by_name = {c["name"]: c for c in ds["communities"]}

    # Accounts: 275 ordinary members + a 25-account amplifier ring created in the same week.
    accounts = []
    used = set()
    for i in range(300):
        while True:
            h = f"@{rng.choice(HANDLE_A)}_{rng.choice(HANDLE_B)}{rng.randint(1, 99)}"
            if h not in used:
                used.add(h)
                break
        ring = i >= 275
        if ring:
            created = datetime(2026, 10, 2) + timedelta(hours=rng.randint(0, 6 * 24))
        else:
            created = datetime(2016, 1, 1) + timedelta(days=rng.randint(0, 3500))
        a = {"id": f"acct-{i + 1:03d}", "handle": h, "created": _iso(created), "ring": ring}
        accounts.append(a)
        if not ring:
            c = ds["communities"][i % len(COMMUNITIES)]
            ds["member_of"].append((a["id"], c["id"]))
            a["community"] = c["name"]
    ds["accounts"] = [{k: v for k, v in a.items() if k in ("id", "handle", "created")} for a in accounts]
    members = {}
    for a in accounts:
        if not a["ring"]:
            members.setdefault(a["community"], []).append(a)
    ring_accounts = [a for a in accounts if a["ring"]]
    fans = members["Football Fans United"][:10]

    post_no = [1]

    def new_post(text, title, when, source, narrative=None, layer="noise", techniques=(), pid=None):
        if pid is None:
            post_no[0] += 1
            pid = f"post-{post_no[0]:03d}"
        p = {"id": pid, "title": title, "text": text, "published": _iso(when), "layer": layer,
             "embedding": embed(title + ". " + text)}
        ds["posts"].append(p)
        ds["published"].append((source["id"], pid))
        if narrative:
            ds["expresses"].append((pid, narrative))
        for t in techniques:
            ds["uses"].append((pid, t))
        return p

    def compose(claim, techniques, layer):
        parts = []
        if layer == "mainstream":
            parts.append("Some residents claim that " + claim[0].lower() + claim[1:].rstrip(".") + ".")
        else:
            parts.append(claim)
        for t in techniques:
            parts.append(rng.choice(PHRASES[t]))
        if layer == "mainstream":
            parts.append("Officials have not yet responded to requests for comment.")
        return " ".join(parts)

    layer_techs = {
        "anonymous": ["doubt", "causal-oversimplification"],
        "fringe": ["loaded-language", "name-calling", "exaggeration", "doubt"],
        "influencer": ["appeal-to-fear", "flag-waving", "loaded-language"],
        "mainstream": ["bandwagon", "doubt"],
    }

    for ni, nar in enumerate(NARRATIVES):
        ds["narratives"].append({"id": nar["id"], "summary": nar["summary"], "topic": nar["topic"]})
        start = T0 + timedelta(days=ni * 4, hours=rng.randint(0, 5))
        posts_by_layer = {"anonymous": [], "fringe": [], "influencer": [], "mainstream": []}
        hero = ni == 0
        posted = {}

        def mk(layer, day, techs, cites, pid=None, source=None):
            src = source or rng.choice(src_by_type[layer])
            when = start + timedelta(days=day, minutes=rng.randint(0, 600))
            # A post can only cite what already exists: if the drawn time falls before a cited post, publish
            # 40-130 minutes after it instead (no extra random draws, so every other value stays the same).
            for c in cites:
                if when <= posted[c["id"]]:
                    when = posted[c["id"]] + timedelta(minutes=40 + len(posted) % 91)
            claim = rng.choice(nar["claims"])
            p = new_post(compose(claim, techs, layer), rng.choice(nar["titles"]), when, src, nar["id"],
                         layer, techs, pid)
            posted[p["id"]] = when
            for c in cites:
                ds["cites"].append((p["id"], c["id"]))
            posts_by_layer[layer].append(p)
            return p

        if hero:
            # The planted 5-hop laundering chain, origin -> national headline over 9 days.
            a0 = mk("anonymous", 0, ["doubt"], [], source=src_by_type["anonymous"][0])
            f1 = mk("fringe", 1, ["doubt", "loaded-language"], [a0], source=src_by_type["fringe"][0])
            f2 = mk("fringe", 3, ["doubt", "loaded-language", "appeal-to-fear"], [f1], source=src_by_type["fringe"][1])
            f3 = mk("fringe", 5, ["loaded-language", "appeal-to-fear", "name-calling"], [f2],
                    source=src_by_type["fringe"][2])
            i1 = mk("influencer", 7, ["appeal-to-fear", "name-calling", "flag-waving"], [f3],
                    source=src_by_type["influencer"][1])
            mk("mainstream", 9, ["bandwagon", "doubt"], [i1], pid="post-001", source=src_by_type["mainstream"][0])
        else:
            mk("anonymous", 0, ["doubt", "causal-oversimplification"], [])

        root = posts_by_layer["anonymous"][0]
        # Branches: fringe echo chamber, influencer pickup, mainstream mentions.
        for _ in range(16 if hero else 15):
            pool = [root] + posts_by_layer["fringe"]
            mk("fringe", rng.randint(1, 6), rng.sample(layer_techs["fringe"], 2), [rng.choice(pool)])
        for _ in range(14 if hero else 15):
            mk("influencer", rng.randint(4, 8), rng.sample(layer_techs["influencer"], 2),
               [rng.choice(posts_by_layer["fringe"])])
        for _ in range(5 if hero else 7):
            pool = posts_by_layer["influencer"] + posts_by_layer["fringe"]
            mk("mainstream", rng.randint(8, 11), ["bandwagon", "doubt"][: rng.randint(1, 2)], [rng.choice(pool)])

        # Fact-check, published two days after the mainstream pickup.
        fcid, fctitle, fctext, _ = nar["factcheck"]
        fc_src = src_by_type["factcheck"][ni % len(src_by_type["factcheck"])]
        fc_when = start + timedelta(days=11, hours=3)
        ds["factchecks"].append({"id": fcid, "title": fctitle, "text": fctext, "verdict": "False",
                                 "published": _iso(fc_when)})
        ds["fc_published"].append((fc_src["id"], fcid))
        ds["debunks"].append((fcid, nar["id"]))

        spread = posts_by_layer["fringe"] + posts_by_layer["influencer"] + posts_by_layer["mainstream"]
        for cname in nar["exposed"]:
            people = rng.sample(members[cname], rng.randint(8, 18))
            for a in people:
                for p in rng.sample(spread, rng.randint(1, 3)):
                    ds["shared"].append((a["id"], p["id"]))
        for cname in nar["reached"]:
            for a in rng.sample(members[cname], rng.randint(3, 9)):
                ds["shared_fc"].append((a["id"], fcid))

        # Ring: boosts most fringe/influencer posts within minutes of publication.
        for p in posts_by_layer["fringe"] + posts_by_layer["influencer"]:
            for a in rng.sample(ring_accounts, rng.randint(12, 22)):
                ds["amplified"].append((a["id"], p["id"], rng.randint(1, 9)))
        # Organic fast fans: real long-standing members who boost influencer posts within minutes.
        # A fixed "fast + several narratives" rule would wrongly flag them; network analysis should not.
        for p in posts_by_layer["influencer"]:
            for a in fans:
                if rng.random() < 0.7:
                    ds["amplified"].append((a["id"], p["id"], rng.randint(2, 12)))
        # Ordinary accounts boost a few posts much later.
        for p in rng.sample(spread, len(spread) // 2):
            for a in rng.sample(accounts[:275], rng.randint(1, 4)):
                ds["amplified"].append((a["id"], p["id"], rng.randint(45, 2880)))

    # Unrelated everyday posts, so matching has something to reject.
    noise_sources = src_by_type["mainstream"] + src_by_type["influencer"] + src_by_type["fringe"]
    for i in range(200 - len(ds["posts"])):
        title, text = NOISE[i % len(NOISE)]
        when = T0 + timedelta(days=rng.randint(0, 20), minutes=rng.randint(0, 1400))
        new_post(text, title, when, rng.choice(noise_sources))

    return ds


if __name__ == "__main__":
    d = build_dataset()
    print({k: len(v) for k, v in d.items()})
