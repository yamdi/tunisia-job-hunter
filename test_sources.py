"""
test_sources.py
Smoke test for feed_parser: fetches the latest job from each source
and sends one Telegram message per source with the title + URL + total count.
Does not touch Gemini or seen.json.
"""

from feed_parser import (
    fetch_keejob,
    fetch_farojob,
    fetch_emploitunisie,
    fetch_offre_emploi,
)
from notifier import send_telegram
import html

SOURCES = [
    ("keejob", fetch_keejob),
    ("farojob", fetch_farojob),
    ("emploitunisie", fetch_emploitunisie),
    ("offre-emploi", fetch_offre_emploi),
]


def main():
    for name, fn in SOURCES:
        print(f"\n=== Testing {name} ===")
        try:
            jobs = fn()
        except Exception as e:
            msg = f"❌ <b>{name}</b> — parser crashed: {html.escape(str(e))}"
            print(msg)
            send_telegram(msg)
            continue

        count = len(jobs)
        print(f"[{name}] parsed {count} jobs")

        if count == 0:
            send_telegram(f"⚠️ <b>{name}</b> — parsed 0 jobs (selectors may need update)")
            continue

        # first job in the list is usually the most recent
        j = jobs[0]
        title = html.escape(j.get("title", "Sans titre"))
        url = j.get("url", "")
        source = html.escape(j.get("source", name))

        msg = (
            f"✅ <b>Test {source}</b>\n"
            f"Parsed: <b>{count}</b> jobs\n"
            f"Latest: {title}\n"
            f"🔗 {html.escape(url)}"
        )
        print(msg)
        send_telegram(msg)


if __name__ == "__main__":
    main()
