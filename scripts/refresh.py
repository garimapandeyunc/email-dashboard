#!/usr/bin/env python3
"""Pull uncmarketing email activity from SMTP2GO and write data.json (counts only, no recipient addresses)."""
import os, json, sys, datetime as dt, urllib.request, collections
KEY = os.environ["SMTP2GO_API_KEY"]
USER = os.environ.get("SMTP2GO_USER", "uncmarketing")
DAYS = int(os.environ.get("DAYS", "30"))
# Subjects that are NOT marketing campaigns but still go out through this sender. Add to this list if needed.
IGNORE = ("Daily Task Reminder", "New Demo Booked", "Appointment Confirmation")
URL = "https://api.smtp2go.com/v3/activity/search"

def call(body):
    req = urllib.request.Request(URL, json.dumps(body).encode(), {"Content-Type": "application/json", "Accept": "application/json", "X-Smtp2go-Api-Key": KEY})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.load(r)["data"]

end = dt.datetime.utcnow(); start = end - dt.timedelta(days=DAYS)
body = {"search_usernames": [USER], "start_date": start.strftime("%Y-%m-%dT00:00:00Z"), "end_date": end.strftime("%Y-%m-%dT23:59:59Z"), "only_latest": True, "limit": 1000}
events = []
while True:
    d = call(body)
    events += d.get("events", [])
    tok = d.get("continue_token")
    if not tok: break
    body["continue_token"] = tok
if events and os.environ.get("DEBUG"): print("example keys:", sorted(events[0].keys()), file=sys.stderr)

agg = collections.defaultdict(lambda: dict(sent=0, delivered=0, opened=0, clicked=0, bounced=0, rejected=0))
for e in events:
    subj = (e.get("subject") or "").strip()
    if not subj or subj.startswith(IGNORE): continue
    day = (e.get("date") or e.get("email_ts") or e.get("sent_at") or e.get("time") or "")[:10]
    if not day: continue
    a = agg[(day, subj)]; st = (e.get("event") or e.get("status") or "").lower()
    a["sent"] += 1
    if st in ("delivered", "opened", "clicked"): a["delivered"] += 1
    if st in ("opened", "clicked"): a["opened"] += 1
    if st == "clicked": a["clicked"] += 1
    if "bounce" in st: a["bounced"] += 1
    if st in ("rejected", "spam"): a["rejected"] += 1

rows = [dict(date=d, campaign=s, **v) for (d, s), v in sorted(agg.items())]
if not rows: sys.exit("No rows came back: check the key, the username and the event fields (run with DEBUG=1)")
json.dump({"updated": dt.datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ"), "source": "SMTP2GO " + USER, "rows": rows}, open("data.json", "w"), indent=1)
print(len(events), "events ->", len(rows), "rows")
