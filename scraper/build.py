"""Step 4: merge index + quest pages + LoTD into site/data.js"""
import json
import re
import unicodedata
from datetime import date

from crawl_index import CATEGORIES, OUT, slug_of

SITE = OUT.parent / "site"
REGIONS = {"eastmarch": "Eastmarch", "falkreath": "Falkreath", "haafingar": "Haafingar",
           "hjaalmarch": "Hjaalmarch", "the-pale": "The Pale", "the-reach": "The Reach",
           "the-rift": "The Rift", "whiterun": "Whiterun", "winterhold": "Winterhold",
           "blackreach": "Blackreach"}
GROUPS = {"full-quests": "Full Quests", "miscellaneous-quests": "Misc Quests",
          "blood-of-kings": "Blood of Kings", "darkened-steel": "Darkened Steel"}
NONE_WORDS = {"none", "n/a", "-", ""}


def fix(s: str) -> str:
    s = unicodedata.normalize("NFKC", s or "")
    s = s.replace("’", "'").replace("‘", "'").replace("“", '"').replace("”", '"')
    s = s.replace("–", "–").replace("\xa0", " ")
    s = re.sub(r"\s+([,.;:!?)'])", r"\1", s)
    s = re.sub(r"(\w)'\s+s\b", r"\1's", s)
    return re.sub(r"\s+", " ", s).strip()


def key(s: str) -> str:
    s = fix(s).lower()
    s = re.sub(r"^(the|a|an)\s+", "", s)
    return re.sub(r"[^a-z0-9]", "", s)


def _tokens(s):
    return set(re.findall(r"[a-z0-9']+", fix(s).lower())) - {"the", "a", "an", "is", "in", "to", "of", "and"}


def clean_conditions(cond):
    cond = [fix(c) for c in cond if len(fix(c)) > 1]
    cond = list(dict.fromkeys(cond))
    keys = [key(c) for c in cond]
    # drop "merged" cells that contain 2+ other conditions
    cond = [c for c, k in zip(cond, keys) if sum(1 for k2 in keys if k2 != k and k2 and k2 in k) < 2]
    out = []
    for c in sorted(cond, key=len, reverse=True):  # longest (most descriptive) first
        t = _tokens(c)
        dup = False
        for o in out:
            to = _tokens(o)
            if key(c) in key(o) or (t and len(t & to) / len(t | to) >= 0.5):
                dup = True
                break
        if not dup:
            out.append(c)
    order = {c: i for i, c in enumerate(cond)}
    return sorted(out, key=lambda c: order[c])


def load(name):
    return json.loads((OUT / name).read_text(encoding="utf-8"))


def main():
    index = load("index.json")
    pages = load("quests_raw.json")
    lotd = load("lotd_raw.json") if (OUT / "lotd_raw.json").exists() else {"entries": [], "pages": {}}

    quests = {}  # id -> quest
    by_key = {}

    def ensure(qid, title):
        if qid not in quests:
            quests[qid] = {"id": qid, "title": fix(title), "url": None, "groups": [], "regions": [],
                           "questId": None, "giver": None, "start": None, "locations": None,
                           "prereqs": [], "conditions": [], "parent": None, "related": [],
                           "npcs": [], "reward": None, "enemy": None, "steps": [], "lotd": []}
        return quests[qid]

    # pages first
    for slug, p in pages.items():
        title = p["title"] or slug.replace("-", " ").title()
        q = ensure(slug, title)
        q["url"] = p["url"]
        by_key[key(q["title"])] = slug
        ib = p["infobox"]
        g = lambda *ks: next((ib[k] for k in ks if k in ib), None)
        if (f := g("Quest Giver", "Quest Givers", "Starter")):
            gname = re.split(r"\s(?:Locations|Prerequisites|Related Quests)\s", fix(f["text"]))[0]
            q["giver"] = {"name": gname, "url": f["links"][0]["url"] if f["links"] else None}
        if (f := g("Locations", "Location")):
            q["locations"] = fix(f["text"])
        if (f := g("Quest ID")):
            q["questId"] = fix(f["text"])
        if (f := g("Reward", "Rewards")):
            q["reward"] = fix(f["text"])
        if (f := g("Enemy Level")):
            cls = g("Class")
            q["enemy"] = fix(f["text"]) + (f" ({fix(cls['text'])})" if cls and fix(cls["text"]) else "")
        if (f := g("NPCs")):
            linked = {fix(l["text"]): l["url"] for l in f["links"]}
            q["npcs"] = [{"name": n, "url": linked.get(n)} for n in
                         [fix(x) for x in re.split(r",|\band\b", f["text"])] if n]
        q["_prereq_field"] = g("Prerequisites", "Prerequisite")
        q["_related_field"] = g("Related Quests", "Related Quest")
        q["_crumbs"] = p.get("crumbs", [])
        q["steps"] = [{"k": b["k"], "t": fix(b["t"])} for b in p["text"]]

    # index rows (add groups/regions, start location, quests with no page)
    for r in index:
        qid = r["slug"] or key(r["name"])
        if qid not in quests and key(r["name"]) in by_key:
            qid = by_key[key(r["name"])]
        q = ensure(qid, r["name"])
        by_key.setdefault(key(r["name"]), qid)
        cat = r["category"]
        if cat in REGIONS and REGIONS[cat] not in q["regions"]:
            q["regions"].append(REGIONS[cat])
        if cat in GROUPS and GROUPS[cat] not in q["groups"]:
            q["groups"].append(GROUPS[cat])
        if not q["questId"] and r.get("id"):
            q["questId"] = fix(" ".join(r["id"]))
        if r.get("starter") and key(" ".join(r["starter"])) not in NONE_WORDS:
            q["start"] = fix(" ".join(r["starter"]))
        q.setdefault("_index_prereqs", []).extend(r.get("prerequisites", []))

    def resolve(text):
        k = key(text)
        if k in by_key:
            return by_key[k]
        return None

    title_keys = sorted(((key(q["title"]), q["id"]) for q in quests.values() if len(key(q["title"])) >= 8),
                        key=lambda t: -len(t[0]))

    # prerequisites
    for q in quests.values():
        pre, cond = [], []
        f = q.pop("_prereq_field", None)
        if f:
            for l in f["links"]:
                s = slug_of(l["url"])
                if s in quests and s != q["id"]:
                    pre.append(s)
            for part in re.split(r",|;", f["text"]):
                part = fix(part)
                if key(part) in NONE_WORDS:
                    continue
                s = resolve(part)
                if s and s != q["id"]:
                    pre.append(s)
                elif not s:
                    cond.append(part)
        for item in q.pop("_index_prereqs", []):
            item = fix(item)
            if key(item) in NONE_WORDS:
                continue
            s = resolve(item)
            if s and s != q["id"]:
                pre.append(s)
            elif not s:
                cond.append(item)
        # parent from breadcrumbs (sub-quest chains)
        crumbs = q.pop("_crumbs", [])
        for c in reversed(crumbs[:-1]):
            s = slug_of(c["url"]) if c.get("url") else None
            if s and s in quests and s != q["id"] and s not in CATEGORIES:
                q["parent"] = s
                break
            if s in CATEGORIES:
                break
        rel = q.pop("_related_field", None)
        if rel:
            for part in [l["text"] for l in rel["links"]] + re.split(r",", rel["text"]):
                s = resolve(part) if part else None
                if s and s != q["id"] and s not in q["related"]:
                    q["related"].append(s)
        cc = clean_conditions(cond)
        # a condition that names another mod quest (and isn't negated) is also a graph edge
        for c in cc:
            lc = c.lower()
            if re.search(r"\bnot\b|unstarted|started|running|in progress", lc):
                continue
            for k2, qid2 in title_keys:
                if qid2 != q["id"] and k2 in key(c) and qid2 not in pre:
                    pre.append(qid2)
        q["prereqs"] = list(dict.fromkeys(pre))
        q["conditions"] = cc

    # break cycles (keep graph a DAG so "available" logic works)
    def edges(q):
        e = list(q["prereqs"])
        if q["parent"] and q["parent"] not in e:
            e.append(q["parent"])
        return e

    state = {}

    def dfs(qid, stack):
        state[qid] = 1
        q = quests[qid]
        for p in edges(q):
            if state.get(p) == 1:
                print(f"  cycle: dropping {p} -> {qid}")
                if p in q["prereqs"]:
                    q["prereqs"].remove(p)
                if q["parent"] == p:
                    q["parent"] = None
            elif p not in state:
                dfs(p, stack)
        state[qid] = 2

    for qid in list(quests):
        if qid not in state:
            dfs(qid, [])

    # LoTD items
    items = []
    for e in lotd["entries"]:
        name = e["item"] or re.sub(r"'\s*quest display", " — quest display", e["label"]).rstrip(":")
        wt = lotd["pages"].get(e["item"]) if e["item"] else None
        acq, qslugs = "", []
        if wt:
            m = re.search(r"==\s*Acquisition\s*==(.*?)(?:\n==[^=]|$)", wt, re.S)
            acq_raw = m.group(1) if m else ""
            qslugs = [slug_of(u) for u in re.findall(r"https?://3dnpc\.com/wiki/[^\s\]|]+", acq_raw)]
            acq = acq_raw
            acq = re.sub(r"</?onlyinclude>", "", acq)
            acq = re.sub(r"\{\{uesp\|[^|}]+\|([^}]+)\}\}", r"\1", acq)
            acq = re.sub(r"\{\{[^}]*\}\}", "", acq)
            acq = re.sub(r"\[\[(?:[^\]|]*\|)?([^\]]+)\]\]", r"\1", acq)
            acq = re.sub(r"\[https?://\S+\s+([^\]]+)\]", r"\1", acq)
            acq = re.sub(r"'''?|<[^>]+>", "", acq)
            acq = fix(acq.replace("\n*", "\n• ").strip().lstrip("*").strip())
            acq = re.sub(r"(\w)'([A-Z])", r"\1 '\2", acq)
            # quest names quoted in the text beat link targets (a quest without its own
            # wiki page is linked to its parent quest's page instead)
            quoted = [by_key[key(m)] for m in re.findall(r"'([^']{4,60}?)'(?:\s|[.,;)]|$)", acq.replace("'s ", "’s ")) if key(m) in by_key]
            if quoted:
                qslugs = quoted
        if e["quest_url"]:
            qs = slug_of(e["quest_url"])
            if qs in GROUPS:  # a whole quest line: map to its final quest(s)
                grp = [x for x in quests.values() if GROUPS[qs] in x["groups"]]
                needed = {p for x in grp for p in x["prereqs"] + ([x["parent"]] if x["parent"] else [])}
                qslugs.extend(x["id"] for x in grp if x["id"] not in needed)
            else:
                qslugs.append(qs)
        qids = []
        for s in qslugs:
            if s in quests:
                qids.append(s)
            elif key(s.replace("-", " ")) in by_key:
                qids.append(by_key[key(s.replace("-", " "))])
        qids = list(dict.fromkeys(qids))
        iid = "lotd-" + re.sub(r"[^a-z0-9]+", "-", (name + "-" + e["section"] + str(e["num"])).lower()).strip("-")
        items.append({"id": iid, "name": fix(name), "section": e["section"], "num": e["num"],
                      "acq": acq, "quests": qids,
                      "wiki": ("https://legacy-of-the-dragonborn.fandom.com/wiki/" + e["item"].replace(" ", "_")) if e["item"] else None})
        for qid in qids:
            quests[qid]["lotd"].append(iid)

    out = {"generated": date.today().isoformat(),
           "quests": sorted(quests.values(), key=lambda q: q["title"].lower()),
           "lotd": items}
    SITE.mkdir(exist_ok=True)
    (SITE / "data.js").write_text("window.QUEST_DATA = " + json.dumps(out, ensure_ascii=False) + ";\n", encoding="utf-8")
    (OUT / "quests.json").write_text(json.dumps(out, indent=1, ensure_ascii=False), encoding="utf-8")

    nq = len(quests)
    print(f"quests: {nq}  with page: {sum(1 for q in quests.values() if q['url'])}")
    print(f"prereq edges: {sum(len(q['prereqs']) for q in quests.values())}  parent edges: {sum(1 for q in quests.values() if q['parent'])}")
    print(f"lotd items: {len(items)}  unmapped: {[i['name'] for i in items if not i['quests']]}")


if __name__ == "__main__":
    main()
