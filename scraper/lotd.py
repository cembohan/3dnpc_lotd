"""Step 3: LoTD Interesting NPCs Room items -> data/lotd_raw.json

Uses the MediaWiki API (batched, 50 titles per call), so only a handful of requests.
"""
import json
import re
import time

import requests

from crawl_index import OUT

API = "https://legacy-of-the-dragonborn.fandom.com/api.php"
H = {"User-Agent": "Mozilla/5.0 (personal quest-tracker project; low-rate)"}
RAW = OUT.parent / "raw" / "lotd"
RAW.mkdir(parents=True, exist_ok=True)


def api(**params):
    params["format"] = "json"
    r = requests.get(API, params=params, headers=H, timeout=30)
    r.raise_for_status()
    time.sleep(1.5)
    return r.json()


def room_sections(wikitext):
    """Return list of (section, number, item_title_or_None, label, quest_url_or_None)."""
    out, section = [], None
    for line in wikitext.splitlines():
        m = re.match(r"=+\s*(.+?)\s*=+\s*$", line.strip("!|colspan=0123456789 \"").strip())
        if line.strip().startswith("===") or line.strip().startswith("=="):
            section = re.sub(r"=", "", line).strip()
            continue
        # cells may hold several "N) ..." entries
        for cell in re.split(r"\|\|?(?=[^|]*\d+\))", line):
            for m in re.finditer(r"(\d+)\)\s*(.+?)(?=(?:<br>)?\s*\d+\)|$)", cell):
                num, rest = m.group(1), m.group(2)
                item = re.search(r"\[\[(?!File:)([^\]|]+)(?:\|[^\]]*)?\]\]", rest)
                quest = re.search(r"\[(http[^\s\]]+)\s+'?([^\]]+?)'?\]", rest)
                label = re.sub(r"\[\[(?:[^\]|]*\|)?([^\]]+)\]\]", r"\1", rest)
                label = re.sub(r"\[http[^\s\]]+\s+([^\]]+)\]", r"\1", label)
                label = re.sub(r"<[^>]+>", " ", label).strip(" '|")
                out.append({
                    "section": section, "num": int(num),
                    "item": item.group(1).strip() if item else None,
                    "label": label,
                    "quest_url": quest.group(1) if quest else None,
                })
    return out


def main():
    room = api(action="parse", page="Interesting_NPCs_Room", prop="wikitext")["parse"]["wikitext"]["*"]
    (RAW / "room.wikitext").write_text(room, encoding="utf-8")
    entries = room_sections(room)
    # Extra titles from the wiki's item category (list_of_items.txt), e.g. the separate
    # volumes the room page lumps into one line.
    extra_file = OUT.parent / "list_of_items.txt"
    if extra_file.exists():
        have = {e["item"] for e in entries if e["item"]}
        extra = [l.strip() for l in extra_file.read_text(encoding="utf-8").splitlines() if len(l.strip()) > 1]
        extra = [t for t in dict.fromkeys(extra) if t not in have and t != "Interesting NPCs Room"]
        for t in extra:
            stem = re.split(r",\s*Vol", t)[0].lower()
            host = next((e for e in entries if stem in (e["label"] or "").lower()), None)
            entries.append({"section": host["section"] if host else "Other", "num": host["num"] if host else 99,
                            "item": t, "label": t, "quest_url": None})
        # drop unlinked placeholder lines now covered by real item pages
        entries = [e for e in entries if e["item"] or e["quest_url"]]
        print("added from list_of_items.txt:", extra)
    titles = sorted({e["item"] for e in entries if e["item"]})
    print(len(entries), "entries,", len(titles), "item pages")
    pages = {}
    for i in range(0, len(titles), 50):
        batch = titles[i:i + 50]
        d = api(action="query", prop="revisions", rvprop="content", rvslots="main",
                titles="|".join(batch), redirects=1)
        redirects = {r["from"]: r["to"] for r in d["query"].get("redirects", [])}
        norm = {n["from"]: n["to"] for n in d["query"].get("normalized", [])}
        bytitle = {}
        for p in d["query"]["pages"].values():
            if "revisions" in p:
                bytitle[p["title"]] = p["revisions"][0]["slots"]["main"]["*"]
        for t in batch:
            t2 = norm.get(t, t)
            t2 = redirects.get(t2, t2)
            pages[t] = bytitle.get(t2)
    (RAW / "items.json").write_text(json.dumps(pages, indent=1, ensure_ascii=False), encoding="utf-8")
    (OUT / "lotd_raw.json").write_text(json.dumps({"entries": entries, "pages": pages}, indent=1, ensure_ascii=False), encoding="utf-8")
    print("missing pages:", [t for t, v in pages.items() if not v])


if __name__ == "__main__":
    main()
