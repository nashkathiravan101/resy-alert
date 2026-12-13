"""
Resy availability alert for Ambassadors Clubhouse NYC.

Checks open tables and sends a push notification to your phone via ntfy.sh.
It does NOT book anything. You book by tapping the link in the alert.
"""

import json
import os
import sys
import time
from datetime import date, datetime, timedelta
from pathlib import Path

import requests

# ---------- Settings ----------
# Blank settings fall back to these defaults.
def setting(name, default):
    return (os.getenv(name) or "").strip() or default

VENUE_SLUG = setting("VENUE_SLUG", "ambassadors-clubhouse-new-york")
VENUE_ID = setting("VENUE_ID", "94741")   # Ambassadors Clubhouse NY
PARTY_SIZES = [int(x) for x in setting("PARTY_SIZES", "2,3,4").split(",") if x.strip()]
DAYS_AHEAD = int(setting("DAYS_AHEAD", "45"))
EARLIEST = setting("EARLIEST", "00:00")   # 24 hours by default
LATEST = setting("LATEST", "23:59")
WEEKDAYS = setting("WEEKDAYS", "")        # Mon=0 ... Sun=6, blank = every day
NTFY_TOPIC = setting("NTFY_TOPIC", "")
SEEN_FILE = Path(setting("SEEN_FILE", "seen.json"))

API_KEY = "VbWk7s3L4KiK5fzlO7JD3Q5EYolJI7n5"
HEADERS = {
    "Authorization": f'ResyAPI api_key="{API_KEY}"',
    "User-Agent": "Mozilla/5.0",
    "Origin": "https://resy.com",
    "Referer": "https://resy.com/",
}
BASE = "https://api.resy.com"


class TemporaryError(Exception):
    """Resy was busy or briefly unreachable. Not a real problem."""


def get(path, params):
    # Try up to 3 times, waiting a little longer each time.
    last = None
    for wait in (0, 10, 30):
        if wait:
            time.sleep(wait)
        try:
            r = requests.get(BASE + path, params=params, headers=HEADERS, timeout=20)
        except requests.RequestException as e:
            last = e
            continue
        if r.status_code == 429 or r.status_code >= 500:
            last = f"HTTP {r.status_code}"
            continue
        r.raise_for_status()
        return r.json()
    raise TemporaryError(last)


def venue_id():
    if VENUE_ID:
        return VENUE_ID
    data = get("/3/venue", {"url_slug": VENUE_SLUG, "location": "ny"})
    return str(data["id"]["resy"])


def open_dates(vid, size):
    start = date.today()
    end = start + timedelta(days=DAYS_AHEAD)
    data = get("/4/venue/calendar", {
        "venue_id": vid,
        "num_seats": size,
        "start_date": start.isoformat(),
        "end_date": end.isoformat(),
    })
    days = set(int(d) for d in WEEKDAYS.split(",") if d.strip())
    out = []
    for day in data.get("scheduled", []):
        if day.get("inventory", {}).get("reservation") != "available":
            continue
        d = date.fromisoformat(day["date"])
        if days and d.weekday() not in days:
            continue
        out.append(d)
    return out


def slots_for(vid, d, size):
    data = get("/4/find", {
        "lat": 0, "long": 0,
        "day": d.isoformat(),
        "party_size": size,
        "venue_id": vid,
    })
    venues = data.get("results", {}).get("venues", [])
    if not venues:
        return []
    found = []
    for s in venues[0].get("slots", []):
        start = s["date"]["start"]
        t = start[11:16]
        if EARLIEST <= t <= LATEST:
            kind = s.get("config", {}).get("type", "")
            found.append((start, kind))
    return found


def notify(lines, size):
    url = f"https://resy.com/cities/new-york-ny/venues/{VENUE_SLUG}?seats={size}"
    body = "\n".join(lines)
    print(body)
    if not NTFY_TOPIC:
        print("NTFY_TOPIC not set; skipping push.")
        return
    requests.post(
        f"https://ntfy.sh/{NTFY_TOPIC}",
        data=body.encode("utf-8"),
        headers={
            "Title": "Ambassadors Clubhouse: table open",
            "Priority": "high",
            "Click": url,
            "Tags": "fork_and_knife",
        },
        timeout=20,
    )


def load_seen():
    try:
        return set(json.loads(SEEN_FILE.read_text()))
    except Exception:
        return set()


def main():
    vid = venue_id()
    sizes = ", ".join(str(s) for s in PARTY_SIZES)
    print(f"Venue {vid}, party sizes {sizes}, {EARLIEST}-{LATEST}")
    seen = load_seen()
    current = set()
    new_lines = []
    first_size = None

    for size in PARTY_SIZES:
        for d in open_dates(vid, size):
            for start, kind in slots_for(vid, d, size):
                key = f"{size}|{start}|{kind}"
                current.add(key)
                if key not in seen:
                    dt = datetime.strptime(start, "%Y-%m-%d %H:%M:%S")
                    label = dt.strftime("%a %b %d, %I:%M %p").replace(" 0", " ")
                    extra = f", {kind}" if kind else ""
                    new_lines.append(f"{label} (party of {size}{extra})")
                    first_size = first_size or size

    if new_lines:
        notify(new_lines, first_size)
    else:
        print("No new slots.")

    SEEN_FILE.write_text(json.dumps(sorted(current)))


if __name__ == "__main__":
    try:
        main()
    except TemporaryError as e:
        # Brief Resy hiccup: skip this round quietly, try again next run.
        print(f"Resy busy ({e}); skipping this round.")
        sys.exit(0)
    except requests.HTTPError as e:
        print(f"Resy request failed: {e}", file=sys.stderr)
        sys.exit(1)
