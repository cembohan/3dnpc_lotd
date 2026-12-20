# Interesting NPCs (3DNPC) Quest Tracker

**Live site: https://3dnpc-guide-lotd-displays.netlify.app/**

Static site that shows the Interesting NPCs quests as a prerequisite graph, with
checkable walkthrough steps and Legacy of the Dragonborn museum items.

- `site/`: the website (open `site/index.html` directly or deploy; Netlify publishes this folder via `netlify.toml`)
- `scraper/`: data pipeline (Python 3.10+, `pip install requests beautifulsoup4`)
- `data/`: intermediate JSON
- `raw/`: local page cache, not in the repo; the scraper creates it so re-runs don't hit the site again

## Refresh the data

```
cd scraper
python crawl_index.py    # quest category tables on 3dnpc.com
python crawl_quests.py   # every quest page (cached, 3s between requests)
python lotd.py           # LoTD wiki: Interesting NPCs Room + item pages (3 API calls)
python build.py          # -> site/data.js
```

Progress is saved in the browser (localStorage). Use the menu to export or import it.
Data comes from the 3dnpc.com wiki and the Legacy of the Dragonborn Fandom wiki (CC BY-SA).
