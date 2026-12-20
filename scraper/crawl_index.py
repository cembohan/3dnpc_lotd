"""Step 1: read every quest category page, collect index-table rows -> data/index.json"""
import json
import pathlib
from urllib.parse import urljoin

from bs4 import BeautifulSoup

import fetch

BASE = "https://3dnpc.com/wiki/interesting-npcs/quests/"
CATEGORIES = [
    "full-quests", "miscellaneous-quests", "blackreach", "blood-of-kings", "darkened-steel",
    "eastmarch", "falkreath", "haafingar", "hjaalmarch", "the-pale", "the-reach",
    "the-rift", "whiterun", "winterhold",
]
OUT = fetch.ROOT / "data"
OUT.mkdir(exist_ok=True)


def slug_of(url: str) -> str:
    return url.split("?")[0].split("#")[0].rstrip("/").split("/")[-1].lower()


def cell_text(td):
    items = [li.get_text(" ", strip=True) for li in td.find_all("li")]
    if items:
        return items
    t = td.get_text(" ", strip=True)
    return [t] if t else []


def cell_links(td, page_url):
    return [{"text": a.get_text(" ", strip=True), "url": fetch.norm(urljoin(page_url, a["href"]))}
            for a in td.find_all("a", href=True)]


def main():
    rows = []
    for cat in CATEGORIES:
        url = BASE + cat + "/"
        html = fetch.get(url)
        if not html:
            continue
        soup = BeautifulSoup(html, "html.parser")
        content = soup.select_one(".entry-content") or soup
        n = 0
        for table in content.find_all("table"):
            header = None
            for tr in table.find_all("tr"):
                cells = tr.find_all(["td", "th"])
                texts = [c.get_text(" ", strip=True) for c in cells]
                if header is None:
                    if any("name" in t.lower() for t in texts):
                        header = ["name" if "name" in t.lower() else t.lower() for t in texts]
                    continue
                if len(cells) != len(header):
                    continue
                rec = {"category": cat}
                for h, c in zip(header, cells):
                    rec[h] = cell_text(c)
                    rec[h + "_links"] = cell_links(c, url)
                name_links = rec.get("name_links") or []
                rec["url"] = name_links[0]["url"] if name_links else None
                rec["slug"] = slug_of(rec["url"]) if rec["url"] else None
                rec["name"] = " ".join(rec.get("name", []))
                if rec["name"]:
                    rows.append(rec)
                n += 1
        print(f"{cat}: {n} rows")
    (OUT / "index.json").write_text(json.dumps(rows, indent=1, ensure_ascii=False), encoding="utf-8")
    print("total", len(rows), "with url", sum(1 for r in rows if r["url"]))


if __name__ == "__main__":
    main()
