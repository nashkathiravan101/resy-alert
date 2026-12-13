"""
Resy availability alert for Ambassadors Clubhouse NYC.

Checks open tables and sends a push notification to your phone via ntfy.sh.
It does NOT book anything. You book by tapping the link in the alert.

Settings come from environment variables (set in GitHub, see README).
"""

import json
import os
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

import requests

# ---------- Settings ----------
VENUE_SLUG = os.getenv("VENUE_SLUG", "ambassadors-clubhouse-new-york")
VENUE_ID = os.getenv("VENUE_ID", "")            # optional; looked up if blank
PARTY_SIZE = int(os.getenv("PARTY_SIZE", "2"))
DAYS_AHEAD = int(os.getenv("DAYS_AHEAD", "45"))  # how far out to look
EARLIEST = os.getenv("EARLIEST", "17:30")        # 24h clock
LATEST = os.getenv("LATEST", "21:30")
# Days of week to include: Mon=0 ... Sun=6. Blank = every day.
WEEKDAYS = os.getenv("WEEKDAYS", "")
NTFY_TOPIC = os.getenv("NTFY_TOPIC", "")
SEEN_FILE = Path(os.getenv("SEEN_FILE", "seen.json"))

# Public key the Resy website itself uses.
API_KEY = "VbWk7s3L4KiK5fzlO7JD3Q5EYolJI7n5"
HEADERS = {
    "Authorization": f'ResyAPI api_key="{API_KEY}"',
    "User-Agent": "Mozilla/5.0",
    "Origin": "https://resy.com",
    "Referer": "https://resy.com/",
}
BASE = "https://api.resy.com"


def get(path, params):
    r = requests.get(BASE + path, params=params, headers=HEADERS, timeout=20)
    r.raise_for_status()
    return r.json()


def venue_id():
    if VENUE_ID:
        return VENUE_ID
    data = get("/3/venue", {"url_slug": VENUE_SLUG, "location": "ny"})
    return str(data["id"]["resy"])


def open_dates(vid):
    """Use the calendar endpoint so we only check dates that have tables."""
    start = date.today()
    end = start + timedelta(days=DAYS_AHEAD)
    data = get("/4/venue/calendar", {
        "venue_id": vid,
        "num_seats": PARTY_SIZE,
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


def slots_for(vid, d):
    data = get("/4/find", {
        "lat": 0, "long": 0,
        "day": d.isoformat(),
        "party_size": PARTY_SIZE,
        "venue_id": vid,
    })
    venues = data.get("results", {}).get("venues", [])
    if not venues:
        return []
    found = []
    for s in venues[0].get("slots", []):
        start = s["date"]["start"]                 # "2026-12-20 19:00:00"
        t = start[11:16]
        if EARLIEST <= t <= LATEST:
            kind = s.get("config", {}).get("type", "")
            found.append((start, kind))
    return found


def notify(lines, vid):
    url = f"https://resy.com/cities/new-york-ny/venues/{VENUE_SLUG}?seats={PARTY_SIZE}"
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
    print(f"Venue {vid}, party of {PARTY_SIZE}, {EARLIEST}-{LATEST}")
    seen = load_seen()
    current = set()
    new_lines = []

    for d in open_dates(vid):
        for start, kind in slots_for(vid, d):
            key = f"{start}|{kind}"
            current.add(key)
            if key not in seen:
                dt = datetime.strptime(start, "%Y-%m-%d %H:%M:%S")
                label = dt.strftime("%a %b %d, %I:%M %p").replace(" 0", " ")
                new_lines.append(f"{label}" + (f" ({kind})" if kind else ""))

    if new_lines:
        notify(new_lines, vid)
    else:
        print("No new slots.")

    # Remember what's open now, so you only get pinged for new ones.
    SEEN_FILE.write_text(json.dumps(sorted(current)))


if __name__ == "__main__":
    try:
        main()
    except requests.HTTPError as e:
        print(f"Resy request failed: {e}", file=sys.stderr)
        sys.exit(1)
