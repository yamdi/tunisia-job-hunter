"""
run_pipeline.py
Keyword-based job hunter.

Logic:
  - Walk from the top of each feed (newest first) and process NEW jobs only:
      * first run (empty seen.json)  → top 10 per source
      * later runs                   → only jobs above the last seen URL
  - For each new job, fetch the full detail page and search for any keyword
    from keywords.txt in title + snippet + description.
  - All matches are sent as ONE combined Telegram message at the end of the run.
  - Every processed URL is stored in seen.json so it is never re-processed.
"""

import os
import re
import json
import sys
import requests
from bs4 import BeautifulSoup

from feed_parser import fetch_keejob, fetch_farojob, fetch_offre_emploi
from notifier import send_telegram

SEEN_FILE = "seen.json"
KEYWORDS_FILE = "keywords.txt"
MAX_PER_SOURCE = 10
DETAIL_MAX_CHARS = 3500

HEADERS = {
    "User-Agent": "Mozilla/5.0 (compatible; TunisiaJobHunter/1.0; personal use)"
}


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def load_keywords():
    if not os.path.exists(KEYWORDS_FILE):
        print(f"[pipeline] {KEYWORDS_FILE} not found")
        sys.exit(1)
    kws = []
    with open(KEYWORDS_FILE, encoding="utf-8") as f:
        for line in f:
            line = line.strip().lower()
            if not line or line.startswith("#"):
                continue
            kws.append(line)
    print(f"[pipeline] loaded {len(kws)} keywords")
    return kws


def load_seen():
    if os.path.exists(SEEN_FILE):
        try:
            with open(SEEN_FILE, encoding="utf-8") as f:
                data = json.load(f)
                if isinstance(data, list):
                    return set(data)
        except Exception as e:
            print(f"[pipeline] could not read {SEEN_FILE}: {e}")
    return set()


def save_seen(seen):
    with open(SEEN_FILE, "w", encoding="utf-8") as f:
        json.dump(sorted(seen), f, ensure_ascii=False, indent=2)


def fetch_details(url: str, fallback: str = "", max_chars: int = DETAIL_MAX_CHARS) -> str:
    """Fetch a job detail page (markdown or HTML) and return plain text."""
    if not url:
        return fallback
    try:
        r = requests.get(url, headers=HEADERS, timeout=10)
        r.raise_for_status()
        if url.lower().endswith((".md", ".txt")):
            text = r.text
        else:
            soup = BeautifulSoup(r.text, "html.parser")
            for tag in soup(["script", "style", "nav", "footer", "header", "aside"]):
                tag.decompose()
            text = soup.get_text(" ", strip=True)
        text = re.sub(r"\s+", " ", text).strip()
        return text[:max_chars]
    except Exception as e:
        print(f"[details] fetch failed for {url}: {e}")
        return (fallback or "")[:max_chars]


def keyword_match(kw: str, text: str) -> bool:
    """Word-boundary match for pure-alpha keywords; literal for others."""
    if re.search(r"[^a-zàâäéèêëîïôöùûüç0-9 ]", kw):
        return kw in text
    return re.search(r"\b" + re.escape(kw) + r"\b", text) is not None


def find_match(text: str, keywords):
    text_low = text.lower()
    for kw in keywords:
        if keyword_match(kw, text_low):
            return kw
    return None


# ---------------------------------------------------------------------------
# Core logic
# ---------------------------------------------------------------------------
def process_source(name, jobs, seen, keywords):
    if not jobs:
        print(f"[{name}] no jobs in feed")
        return []

    to_process = []
    for job in jobs:
        url = job.get("url")
        if not url:
            continue
        if url in seen:
            break
        to_process.append(job)
        if len(to_process) >= MAX_PER_SOURCE:
            break

    if not to_process:
        print(f"[{name}] 0 new jobs")
        return []

    print(f"[{name}] processing {len(to_process)} new jobs")

    matches = []
    for job in to_process:
        url = job.get("url")
        title = job.get("title", "")
        snippet = job.get("snippet", "")

        detail = fetch_details(url, snippet)
        combined = f"{title} {snippet} {detail}"

        kw = find_match(combined, keywords)
        if kw:
            print(f"    ✅ match ({kw}): {title}")
            matches.append({
                "source": name,
                "title": title,
                "url": url,
                "kw": kw,
            })
        else:
            print(f"    — no match: {title}")

        seen.add(url)

    return matches


def build_message(matches):
    import html as h
    lines = [f"🎯 <b>{len(matches)} new matching job(s)</b>", ""]
    for i, m in enumerate(matches, 1):
        title = h.escape(m["title"])
        url = h.escape(m["url"])
        kw = h.escape(m["kw"])
        src = h.escape(m["source"])
        lines.append(f"{i}) <b>{title}</b>  [{src}]")
        lines.append(f"    kw: <code>{kw}</code>")
        lines.append(f"    🔗 {url}")
        lines.append("")
    return "\n".join(lines)


def main():
    keywords = load_keywords()
    seen = load_seen()
    print(f"[pipeline] currently seen={len(seen)} URLs")

    all_matches = []

    for name, fn in [
        ("keejob", fetch_keejob),
        ("farojob", fetch_farojob),
        ("offre-emploi", fetch_offre_emploi),
    ]:
        print(f"\n=== {name} ===")
        try:
            jobs = fn()
        except Exception as e:
            print(f"[{name}] fetch failed: {e}")
            continue

        print(f"[{name}] total jobs from feed: {len(jobs)}")
        matches = process_source(name, jobs, seen, keywords)
        all_matches.extend(matches)
        save_seen(seen)

    print(f"\n[pipeline] total matches: {len(all_matches)}")
    if all_matches:
        ok = send_telegram(build_message(all_matches))
        print(f"[pipeline] Telegram sent: {ok}")
    else:
        print("[pipeline] no matches this run, no Telegram sent")


if __name__ == "__main__":
    main()
