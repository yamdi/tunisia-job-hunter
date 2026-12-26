"""
run_pipeline.py
1. Fetch jobs from Tanitjobs & Keejob official feeds
2. Skip jobs already in seen.json
3. Score new jobs against cv.txt via Gemini
4. Send Telegram alert if score >= 80
5. Save seen.json incrementally
"""

import os
import json
import time
import sys

from feed_parser import fetch_all
from cv_matcher import score_job, fetch_job_details
from notifier import send_telegram, format_job_alert

SCORE_THRESHOLD = 80
MAX_JOBS_PER_RUN = 5        # fast runs (~1-2 min total)
SLEEP_BETWEEN_CALLS = 3.0   # safe under Gemini free RPM limit
SEEN_FILE = "seen.json"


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


def main():
    if not os.path.exists("cv.txt"):
        print("[pipeline] cv.txt not found")
        sys.exit(1)
    cv_text = open("cv.txt", encoding="utf-8").read()

    seen = load_seen()
    all_jobs = fetch_all()
    print(f"[pipeline] total jobs from feeds: {len(all_jobs)}")

    batch_seen = set()
    new_jobs = []
    for j in all_jobs:
        url = j.get("url")
        if not url or url in seen or url in batch_seen:
            continue
        batch_seen.add(url)
        new_jobs.append(j)

    print(f"[pipeline] new jobs to evaluate: {len(new_jobs)}")
    if not new_jobs:
        print("[pipeline] nothing new — exiting.")
        return

    to_process = new_jobs[:MAX_JOBS_PER_RUN]
    print(f"[pipeline] processing {len(to_process)} jobs this run")

    alerts_sent = 0
    evaluated = 0

    for i, job in enumerate(to_process, 1):
        title = job.get("title", "")
        url = job.get("url", "")
        print(f"\n[{i}/{len(to_process)}] ({job.get('source')}) {title}")
        print(f"    URL: {url}")

        details = fetch_job_details(url, job.get("snippet", ""))
        score, reason = score_job(cv_text, title, details)

        if score is None:
            print(f"    ⚠️ scoring failed ({reason}); retrying once in 15s...")
            time.sleep(15)
            score, reason = score_job(cv_text, title, details)

        if score is None:
            print("    ❌ failed again — will retry next run")
            time.sleep(SLEEP_BETWEEN_CALLS)
            continue

        evaluated += 1
        print(f"    Score: {score}/100 — {reason}")

        if score >= SCORE_THRESHOLD:
            msg = format_job_alert(job, score, reason)
            ok = send_telegram(msg)
            if ok:
                alerts_sent += 1
                print("    ✅ Telegram alert sent")
            else:
                print("    ❌ Telegram send failed — retry next run")
                time.sleep(SLEEP_BETWEEN_CALLS)
                continue

        seen.add(url)
        save_seen(seen)  # save progress after every job
        time.sleep(SLEEP_BETWEEN_CALLS)

    print(f"\n[pipeline] done. Evaluated: {evaluated}, Alerts sent: {alerts_sent}, Total seen: {len(seen)}")


if __name__ == "__main__":
    main()
