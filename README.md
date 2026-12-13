# Ambassadors Clubhouse table alert

Checks Resy every 5 minutes and pings your phone (via the free ntfy app) when a new table opens.
It never books anything. Tap the alert, and it opens the Resy page so you can book it yourself.

## Settings (GitHub repo > Settings > Secrets and variables > Actions)

Secret (required):
- `NTFY_TOPIC`: your private topic name, e.g. `nash-ambassadors-8x2k91`

Variables (optional):
- `PARTY_SIZE`: default `2`
- `EARLIEST` / `LATEST`: time window, 24h clock. Default `17:30` / `21:30`
- `DAYS_AHEAD`: how many days out to look. Default `45`
- `WEEKDAYS`: only these days. Mon=0 ... Sun=6. Example `4,5` = Fri and Sat. Blank = all

## Run locally (optional)

    pip install requests
    NTFY_TOPIC=your-topic python check_resy.py
