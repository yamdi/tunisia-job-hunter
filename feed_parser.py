"""
feed_parser.py
Fetches job listings from:
  - Keejob (official llms-full.txt feed)
  - Farojob (HTML listing pages)
  - EmploiTunisie.com (HTML listing pages, /recherche-jobs-tunisie/)
  - Offre-emploi.tn (HTML listing pages)
"""

import re
import requests
from bs4 import BeautifulSoup

HEADERS = {
    "User-Agent": "Mozilla/5.0 (compatible; TunisiaJobHunter/1.0; personal use)"
}

KEEJOB_FEED = "https://www.keejob.com/llms-full.txt"


# ---------------------------------------------------------------------------
# Keejob — official llms-full.txt feed
# ---------------------------------------------------------------------------
def fetch_keejob():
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


# ---------------------------------------------------------------------------
# Farojob — HTML listing pages
# ---------------------------------------------------------------------------
def fetch_farojob(max_pages: int = 3):
    BASE = "https://www.farojob.net"
    JOBS_URL = f"{BASE}/jobs/page/"
    jobs = []

    for page in range(1, max_pages + 1):
        try:
            r = requests.get(f"{JOBS_URL}{page}/", headers=HEADERS, timeout=30)
            r.raise_for_status()
        except Exception as e:
            print(f"[farojob] page {page} fetch failed: {e}")
            break

        soup = BeautifulSoup(r.text, "html.parser")
        articles = soup.select("article.loadmore-item.noo_job")
        if not articles:
            print(f"[farojob] no jobs on page {page} — stopping")
            break

        for article in articles:
            try:
                title_tag = article.select_one("h3.loop-item-title a")
                if not title_tag:
                    continue
                title = title_tag.get_text(strip=True)
                url = title_tag.get("href", "")

                company_tag = article.select_one("span.job-company a span")
                company = company_tag.get_text(strip=True) if company_tag else ""

                contract_tag = article.select_one("span.job-type a span")
                contract = contract_tag.get_text(strip=True) if contract_tag else ""

                location_tag = article.select_one("span.job-location a em")
                location = location_tag.get_text(strip=True) if location_tag else ""
                city = location.split(",")[0].strip() if location else ""

                date_tag = article.select_one("span.job-date__posted")
                date = date_tag.get_text(strip=True) if date_tag else ""

                jobs.append({
                    "source": "farojob",
                    "title": title,
                    "company": company,
                    "city": city,
                    "contract": contract,
                    "date": date,
                    "work_mode": "",
                    "url": url if url.startswith("http") else BASE + url,
                    "snippet": f"{company} · {city} · {contract}".strip(" ·"),
                })
            except Exception as e:
                print(f"[farojob] parse error: {e}")
                continue

    print(f"[farojob] parsed {len(jobs)} jobs")
    return jobs


# ---------------------------------------------------------------------------
# EmploiTunisie.com — HTML listing pages
# URL: https://www.emploitunisie.com/recherche-jobs-tunisie/?page=N
# Selectors confirmed by working scraper: div.card-job
# ---------------------------------------------------------------------------
def fetch_emploitunisie(max_pages: int = 3):
    BASE = "https://www.emploitunisie.com"
    LISTING = f"{BASE}/recherche-jobs-tunisie/"
    jobs = []

    for page in range(1, max_pages + 1):
        url = LISTING if page == 1 else f"{LISTING}?page={page}"
        try:
            r = requests.get(url, headers=HEADERS, timeout=30)
            r.raise_for_status()
        except Exception as e:
            print(f"[emploitunisie] page {page} fetch failed: {e}")
            break

        soup = BeautifulSoup(r.text, "html.parser")
        cards = soup.select("div.card-job")
        if not cards:
            print(f"[emploitunisie] no jobs on page {page} — stopping")
            break

        for card in cards:
            try:
                # Link: prefer data-href, fallback to h3 a
                href = card.get("data-href", "").strip()
                title_tag = card.select_one("h3 a")
                if not title_tag:
                    continue
                title = title_tag.get_text(strip=True)
                if not href:
                    href = title_tag.get("href", "")

                if not title or not href:
                    continue

                # Company
                comp_tag = card.select_one(".card-job-company")
                company = comp_tag.get_text(strip=True) if comp_tag else ""

                # Location: any <li> containing "Région"
                city = ""
                for li in card.select("ul li"):
                    txt = li.get_text(" ", strip=True)
                    if "Région" in txt:
                        city = txt.replace("Région de :", "").replace("Région", "").strip(" :")
                        break

                # Date
                date_tag = card.select_one("time")
                date = ""
                if date_tag:
                    date = date_tag.get("datetime") or date_tag.get_text(strip=True)

                # Contract (often not in card; leave empty)
                contract = ""

                jobs.append({
                    "source": "emploitunisie",
                    "title": title,
                    "company": company,
                    "city": city,
                    "contract": contract,
                    "date": date,
                    "work_mode": "",
                    "url": href if href.startswith("http") else BASE + href,
                    "snippet": f"{company} · {city}".strip(" ·"),
                })
            except Exception as e:
                print(f"[emploitunisie] parse error: {e}")
                continue

    print(f"[emploitunisie] parsed {len(jobs)} jobs")
    return jobs


# ---------------------------------------------------------------------------
# Offre-emploi.tn — HTML listing pages
# ---------------------------------------------------------------------------
def fetch_offre_emploi(max_pages: int = 3):
    BASE = "https://www.offre-emploi.tn"
    JOBS_URL = f"{BASE}/offres-emploi/page/"
    jobs = []

    for page in range(1, max_pages + 1):
        try:
            r = requests.get(f"{JOBS_URL}{page}/", headers=HEADERS, timeout=30)
            r.raise_for_status()
        except Exception as e:
            print(f"[offre-emploi] page {page} fetch failed: {e}")
            break

        soup = BeautifulSoup(r.text, "html.parser")
        articles = soup.select("article.js_result_row")
        articles = [a for a in articles if a.select_one("div.jobTitle")]
        if not articles:
            print(f"[offre-emploi] no jobs on page {page} — stopping")
            break

        for article in articles:
            try:
                title_tag = article.select_one("div.jobTitle h2 a")
                if not title_tag:
                    continue
                title = title_tag.get_text(strip=True)
                url = title_tag.get("href", "")

                loc_links = article.select("div.location a")
                sector = loc_links[0].get_text(strip=True) if len(loc_links) > 0 else ""
                city = loc_links[1].get_text(strip=True) if len(loc_links) > 1 else ""

                preview_tag = article.select_one("div.preview")
                description = preview_tag.get_text(strip=True) if preview_tag else ""

                time_tag = article.select_one("time")
                date = time_tag.get_text(strip=True) if time_tag else ""

                jobs.append({
                    "source": "offre-emploi",
                    "title": title,
                    "company": "",
                    "city": city,
                    "contract": "",
                    "date": date,
                    "work_mode": "",
                    "url": url if url.startswith("http") else BASE + url,
                    "snippet": f"{sector} · {city} · {description[:150]}".strip(" ·"),
                })
            except Exception as e:
                print(f"[offre-emploi] parse error: {e}")
                continue

    print(f"[offre-emploi] parsed {len(jobs)} jobs")
    return jobs


# ---------------------------------------------------------------------------
# Aggregate all sources
# ---------------------------------------------------------------------------
def fetch_all():
    """Return all jobs from all active sources."""
    return (
        fetch_keejob()
        + fetch_farojob()
        + fetch_emploitunisie()
        + fetch_offre_emploi()
    )


if __name__ == "__main__":
    all_jobs = fetch_all()
    print(f"\nTotal jobs: {len(all_jobs)}")
    for j in all_jobs[:10]:
        print(f"  - [{j['source']}] {j['title']} -> {j['url']}")
