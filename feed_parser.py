"""
feed_parser.py
Fetches job listings from the official public feeds of Tanitjobs and Keejob.
These feeds are published by the sites themselves and regenerated every 15 minutes.
No HTML scraping is performed.
"""

import re
import requests
from datetime import datetime

HEADERS = {
    "User-Agent": "Mozilla/5.0 (compatible; TunisiaJobHunter/1.0; personal use)"
}

TANITJOBS_FEED = "https://www.tanitjobs.com/llms-full.txt"
KEEJOB_FEED = "https://www.keejob.com/llms-full.txt"


def fetch_tanitjobs():
    """
    Tanitjobs feed: one job per line, pipe-delimited.
    Expected fields (approx):
      Title | Company | City | Contract | Date | URL | MD-URL | Work-mode
    We keep fields safe with fallbacks so a missing field doesn't break the run.
    """
    jobs = []
    try:
        r = requests.get(TANITJOBS_FEED, headers=HEADERS, timeout=60)
        r.raise_for_status()
        text = r.text
    except Exception as e:
        print(f"[tanitjobs] fetch failed: {e}")
        return jobs

    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "|" not in line:
            continue

        parts = [p.strip() for p in line.split("|")]
        if len(parts) < 5:
            continue

        title = parts[0]
        company = parts[1] if len(parts) > 1 else ""
        city = parts[2] if len(parts) > 2 else ""
        contract = parts[3] if len(parts) > 3 else ""
        date = parts[4] if len(parts) > 4 else ""
        url = parts[5] if len(parts) > 5 else ""
        md_url = parts[6] if len(parts) > 6 else ""
        work_mode = parts[7] if len(parts) > 7 else ""

        if not title or not url:
            continue

        # Prefer the markdown detail URL if present, else the html URL
        detail_url = md_url or url

        jobs.append({
            "source": "tanitjobs",
            "title": title,
            "company": company,
            "city": city,
            "contract": contract,
            "date": date,
            "work_mode": work_mode,
            "url": detail_url,
            "snippet": f"{company} · {city} · {contract} · {work_mode}".strip(" ·"),
        })

    print(f"[tanitjobs] parsed {len(jobs)} jobs")
    return jobs


def fetch_keejob():
    """
    Keejob feed: markdown-style links.
    Line pattern:
      - [Title](https://www.keejob.com/offres-emploi/....md): Company · City · Contract · Mode · date
    """
    jobs = []
    try:
        r = requests.get(KEEJOB_FEED, headers=HEADERS, timeout=60)
        r.raise_for_status()
        text = r.text
    except Exception as e:
        print(f"[keejob] fetch failed: {e}")
        return jobs

    pattern = re.compile(
        r"-\s*\[(.+?)\]\((https?://[^\)]+)\)\s*:?\s*(.*)"
    )

    for line in text.splitlines():
        line = line.strip()
        m = pattern.match(line)
        if not m:
            continue

        title = m.group(1).strip()
        url = m.group(2).strip()
        meta = m.group(3).strip()

        if not title or not url:
            continue

        jobs.append({
            "source": "keejob",
            "title": title,
            "company": "",
            "city": "",
            "contract": "",
            "date": "",
            "work_mode": "",
            "url": url,
            "snippet": meta,
        })

    print(f"[keejob] parsed {len(jobs)} jobs")
    return jobs


def fetch_all():
    """Return all jobs from both feeds."""
    return fetch_tanitjobs() + fetch_keejob()


if __name__ == "__main__":
    all_jobs = fetch_all()
    print(f"\nTotal jobs: {len(all_jobs)}")
    for j in all_jobs[:5]:
        print(f"  - [{j['source']}] {j['title']} -> {j['url']}")
