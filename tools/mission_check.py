"""Nightly mission check: python3 -I tools/mission_check.py
Prints today's (America/New_York) finished Missions for each kid as JSON, so the
nightly task can compare Gio's against his real Riverside studio. Read-only."""
import json, urllib.request, datetime
from zoneinfo import ZoneInfo

URL = "https://dtcsjhxfnjxnfeyfeeaj.supabase.co/rest/v1/child_state?child_id=eq.{}&select=state"
KEY = "sb_publishable_-Nct9kceaJsPAlZ8jhStGw_EujErrUK"
today = datetime.datetime.now(ZoneInfo("America/New_York")).strftime("%a %b %d %Y")
out = {"date": today, "kids": {}}
for cid in ("gio", "valentino"):
    req = urllib.request.Request(URL.format(cid), headers={"apikey": KEY, "Authorization": "Bearer " + KEY})
    st = json.load(urllib.request.urlopen(req))[0]["state"]
    out["kids"][cid] = [{
        "part": m.get("part", 0) + 1, "title": m.get("title"), "extra": m.get("extra"),
        "finished_at_utc": datetime.datetime.utcfromtimestamp(m["at"] / 1000).isoformat() + "Z" if m.get("at") else None,
        "riverside_should_show": m.get("rv"), "steps_ticked": len(m.get("doneList") or []),
        "proof_checks": m.get("proof"), "finished_without_passing_proof": m.get("proofSkipped", False),
        "check_answers_disputed": [c.get("q") for c in m.get("check", []) if c.get("disputed")],
        "make_minutes": m.get("makeMins"),
    } for m in st.get("missionLog", []) if m.get("date") == today]
print(json.dumps(out, indent=1))
