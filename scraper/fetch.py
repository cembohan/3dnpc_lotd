"""Polite cached fetcher for 3dnpc.com wiki pages.

Every page is saved under raw/pages/ and never re-downloaded.
Waits DELAY seconds between real network requests.
"""
import hashlib
import pathlib
import time

import codecs

import requests


def _cp1252_fallback(err):
    bad = err.object[err.start:err.end]
    return bad.decode("cp1252", errors="replace"), err.end


codecs.register_error("cp1252fb", _cp1252_fallback)

ROOT = pathlib.Path(__file__).resolve().parent.parent
CACHE = ROOT / "raw" / "pages"
CACHE.mkdir(parents=True, exist_ok=True)
DELAY = 3.0
HEADERS = {"User-Agent": "Mozilla/5.0 (personal quest-tracker project; low-rate)"}

_last = 0.0
_session = requests.Session()
_session.headers.update(HEADERS)


def norm(url: str) -> str:
    url = url.split("#")[0].replace("http://", "https://")
    if not url.endswith("/") and "?" not in url:
        url += "/"
    return url


def cache_path(url: str) -> pathlib.Path:
    slug = url.rstrip("/").split("/")[-1] or "index"
    h = hashlib.md5(url.encode()).hexdigest()[:8]
    return CACHE / f"{slug[:80]}_{h}.html"


def get(url: str) -> str | None:
    global _last
    url = norm(url)
    p = cache_path(url)
    if p.exists():
        return p.read_bytes().decode("utf-8", errors="cp1252fb")
    wait = DELAY - (time.time() - _last)
    if wait > 0:
        time.sleep(wait)
    _last = time.time()
    try:
        r = _session.get(url, timeout=30)
    except requests.RequestException as e:
        print("  ERR", url, e)
        return None
    if r.status_code != 200:
        print("  HTTP", r.status_code, url)
        return None
    p.write_bytes(r.content)
    return r.content.decode("utf-8", errors="cp1252fb")
