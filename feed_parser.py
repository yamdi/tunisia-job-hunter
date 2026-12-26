"""
feed_parser.py
Sources:
  - Keejob (official llms-full.txt feed, feed order = newest first)
  - Farojob (HTML listing pages)
  - EmploiTunisie.com (Selenium headless, div.card.card-job)
  - Offre-emploi.tn (HTML listing pages)
"""

import re
import time
import requests
from itertools import zip_longest
from urllib.parse import urljoin
from bs4 import BeautifulSoup

HEADERS = {
    "User-Agent": "Mozilla/5.0 (compatible; TunisiaJobHunter/1.0; personal use)"
}

KEEJOB_FEED = "https://www.keejob.com/llms-full.txt"


# ---------------------------------------------------------------------------
# Keejob — official llms-full.txt feed (no sorting; feed is newest-first)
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

        title = m.group(1).strip().replace("\\_", "_")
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
# EmploiTunisie.com — Selenium headless
# Selector confirmed: div.card.card-job
# Needs ~8s load + scroll before cards appear
# ---------------------------------------------------------------------------
def fetch_emploitunisie(max_pages: int = 2):
    from selenium import webdriver
    from selenium.webdriver.chrome.options import Options

    BASE = "https://www.emploitunisie.com"
    LISTING = f"{BASE}/recherche-jobs-tunisie/"
    jobs = []
    driver = None

    try:
        options = Options()
        options.add_argument("--headless=new")
        options.add_argument("--no-sandbox")
        options.add_argument("--disable-dev-shm-usage")
        options.add_argument("--disable-gpu")
        options.add_argument("--window-size=1920,1080")
        options.add_argument("--disable-blink-features=AutomationControlled")
        options.add_argument(
            "user-agent=Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
            "(KHTML, like Gecko) Chrome/120.0 Safari/537.36"
        )

        driver = webdriver.Chrome(options=options)

        for page in range(0, max_pages):
            url = LISTING + (f"?page={page}" if page > 0 else "")
            print(f"[emploitunisie] loading page {page}: {url}")
            driver.get(url)

            # Wait for JS + lazy content
            time.sleep(8)
            driver.execute_script("window.scrollTo(0, document.body.scrollHeight)")
            time.sleep(2)

            soup = BeautifulSoup(driver.page_source, "html.parser")
            cards = soup.select("div.card.card-job")

            if not cards:
                print(f"[emploitunisie] no cards on page {page} — stopping")
                break

            for card in cards:
                try:
                    title_el = card.select_one("h3, h2")
                    if not title_el or not title_el.get_text(strip=True):
                        continue

                    raw_title = title_el.get_text(strip=True)
                    # Often "Title - Location"
                    if " - " in raw_title:
                        title, loc_from_title = raw_title.rsplit(" - ", 1)
                        title = title.strip()
                        loc_from_title = loc_from_title.strip()
                    else:
                        title = raw_title
                        loc_from_title = ""

                    link_el = card.select_one("a[href]")
                    href = (card.get("data-href") or (link_el.get("href") if link_el else "") or "").strip()
                    if not title or not href:
                        continue

                    comp_el = card.select_one("a.card-job-company, .company-name")
                    company = comp_el.get_text(strip=True) if comp_el else ""

                    city = ""
                    for li in card.select("ul li"):
                        txt = li.get_text(" ", strip=True)
                        if "Région" in txt:
                            city = (
                                txt.replace("Région de :", "")
                                .replace("Région", "")
                                .strip(" :")
                            )
                            break

                    if not city and loc_from_title:
                        city = loc_from_title

                    date_tag = card.select_one("time")
                    date = ""
                    if date_tag:
                        date = date_tag.get("datetime") or date_tag.get_text(strip=True)

                    desc_el = card.select_one(".card-job-description")
                    snippet = desc_el.get_text(separator=" ", strip=True)[:300] if desc_el else ""

                    jobs.append({
                        "source": "emploitunisie",
                        "title": title,
                        "company": company,
                        "city": city,
                        "contract": "",
                        "date": date,
                        "work_mode": "",
                        "url": urljoin(BASE, href),
                        "snippet": snippet or f"{company} · {city}".strip(" ·"),
                    })
                except Exception as e:
                    print(f"[emploitunisie] parse error: {e}")
                    continue

            print(f"[emploitunisie] page {page} parsed {len(cards)} cards")

    except Exception as e:
        print(f"[emploitunisie] selenium failed: {e}")
    finally:
        if driver:
            driver.quit()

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
# Aggregate all sources with round-robin interleaving
# ---------------------------------------------------------------------------
def fetch_all():
    groups = [
        fetch_keejob(),
        fetch_farojob(),
        fetch_emploitunisie(),
        fetch_offre_emploi(),
    ]

    interleaved = []
    for batch in zip_longest(*groups):
        for item in batch:
            if item is not None:
                interleaved.append(item)

    print(f"[parser] total interleaved jobs: {len(interleaved)}")
    return interleaved


if __name__ == "__main__":
    all_jobs = fetch_all()
    print(f"\nTotal jobs: {len(all_jobs)}")
    for j in all_jobs[:10]:
        print(f"  - [{j['source']}] {j['title']} -> {j['url']}")
