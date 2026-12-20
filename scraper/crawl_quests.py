"""Step 2: fetch each quest page, parse its infobox + walkthrough -> data/quests_raw.json

Follows links to other quest pages found in infoboxes / text (sub-quests are often
only linked from their parent quest's page).
"""
import json
import re
from collections import deque
from urllib.parse import urljoin

from bs4 import BeautifulSoup

import fetch
from crawl_index import CATEGORIES, OUT, slug_of

CATEGORY_SLUGS = set(CATEGORIES) | {"quests", "interesting-npcs", "wiki"}


def is_quest_url(url: str) -> bool:
    if "3dnpc.com/wiki/" not in url or "?" in url:
        return False
    path = url.split("3dnpc.com/wiki/")[1]
    if "/locations/" in path or "/books/" in path or "/followers/" in path:
        return False
    if "quests/" not in path and "full-quests/" not in path:
        return False
    return slug_of(url) not in CATEGORY_SLUGS


def links(el, page_url):
    return [{"text": a.get_text(" ", strip=True), "url": fetch.norm(urljoin(page_url, a["href"]))}
            for a in el.find_all("a", href=True)]


def parse_infobox(table, page_url):
    box = {"title": None, "fields": {}}
    for tr in table.find_all("tr"):
        cells = tr.find_all(["th", "td"], recursive=False)
        if len(cells) == 1:
            if box["title"] is None:
                box["title"] = cells[0].get_text(" ", strip=True)
            continue
        for i in range(0, len(cells) - 1, 2):
            key = cells[i].get_text(" ", strip=True).rstrip(":")
            val = cells[i + 1]
            if key:
                box["fields"][key] = {
                    "text": val.get_text(" ", strip=True),
                    "links": links(val, page_url),
                }
    return box


def find_infobox(content):
    for table in content.find_all("table"):
        heads = {c.get_text(" ", strip=True).lower().rstrip(":") for c in table.find_all(["th", "td"])}
        if heads & {"quest giver", "prerequisites", "quest id", "related quests"}:
            return table
    return None


def walkthrough(content, infobox):
    """Paragraphs/headings/lists after the infobox, as light HTML-ish blocks."""
    blocks = []
    start = infobox if infobox is not None else None
    elems = start.find_all_next() if start is not None else content.find_all()
    for el in elems:
        if el.name in ("p", "h2", "h3", "h4", "li") and content in el.parents:
            if el.name == "li" and el.find_parent("table"):
                continue
            if el.name == "p" and el.find_parent("li"):
                continue
            t = el.get_text(" ", strip=True)
            if t:
                kind = "h" if el.name.startswith("h") or (el.name == "p" and el.find("strong") and len(t) < 80 and el.get_text(strip=True) == el.find("strong").get_text(strip=True)) else el.name
                blocks.append({"k": kind, "t": t})
    return blocks


def parse_quest(url, html):
    soup = BeautifulSoup(html, "html.parser")
    content = soup.select_one(".incsub_wiki_content") or soup.select_one(".entry-content")
    title_el = soup.select_one("h1.entry-title") or soup.find("h1")
    crumbs = [{"text": a.get_text(" ", strip=True), "url": fetch.norm(urljoin(url, a["href"])) if a.get("href") else None}
              for a in soup.select(".incsub_wiki_top .incsub_wiki_crumbs")]
    if content is None:
        return None, []
    table = find_infobox(content)
    box = parse_infobox(table, url) if table is not None else {"title": None, "fields": {}}
    q = {
        "url": url,
        "slug": slug_of(url),
        "title": title_el.get_text(" ", strip=True) if title_el else box["title"],
        "crumbs": crumbs,
        "infobox": box["fields"],
        "has_infobox": table is not None,
        "text": walkthrough(content, table),
    }
    found = [l["url"] for l in links(content, url) if is_quest_url(l["url"])]
    return q, found


def main():
    index = json.loads((OUT / "index.json").read_text(encoding="utf-8"))
    queue = deque(r["url"] for r in index if r["url"])
    # also any quest link inside index tables (e.g. prerequisites)
    for r in index:
        for k, v in r.items():
            if k.endswith("_links"):
                queue.extend(l["url"] for l in v if is_quest_url(l["url"]))
    seen_slugs, quests = set(), {}
    while queue:
        url = fetch.norm(queue.popleft())
        s = slug_of(url)
        if s in seen_slugs:
            continue
        seen_slugs.add(s)
        html = fetch.get(url)
        if not html:
            continue
        q, found = parse_quest(url, html)
        if not q:
            continue
        quests[s] = q
        print(f"[{len(quests):3}] {q['title']}  (infobox={q['has_infobox']}, +{len(found)} links)")
        queue.extend(found)
    (OUT / "quests_raw.json").write_text(json.dumps(quests, indent=1, ensure_ascii=False), encoding="utf-8")
    print("saved", len(quests))


if __name__ == "__main__":
    main()
