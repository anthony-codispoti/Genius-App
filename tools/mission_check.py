"""Nightly mission check: python3 -I tools/mission_check.py
Prints today's (America/New_York) finished Missions for each kid as JSON, so the
nightly task can compare Gio's against his real Riverside studio and look at
Valentino's pixel art. Art pictures saved with a Mission are written to
mission_images/ next to where it runs (image_file). Read-only on the app data."""
import json, urllib.request, datetime, base64, os
from zoneinfo import ZoneInfo

URL = "https://dtcsjhxfnjxnfeyfeeaj.supabase.co/rest/v1/child_state?child_id=eq.{}&select=state"
KEY = "sb_publishable_-Nct9kceaJsPAlZ8jhStGw_EujErrUK"
today = datetime.datetime.now(ZoneInfo("America/New_York")).strftime("%a %b %d %Y")
out = {"date": today, "kids": {}}
for cid in ("gio", "valentino"):
    req = urllib.request.Request(URL.format(cid), headers={"apikey": KEY, "Authorization": "Bearer " + KEY})
    st = json.load(urllib.request.urlopen(req))[0]["state"]
    def img_file(m, i):
        d = m.get("artImage")
        if not d or "," not in d:
            return None
        os.makedirs("mission_images", exist_ok=True)
        path = os.path.abspath(f"mission_images/{cid}-part{m.get('part', 0) + 1}-{i}.png")
        with open(path, "wb") as f:
            f.write(base64.b64decode(d.split(",", 1)[1]))
        return path
    todays = [m for m in st.get("missionLog", []) if m.get("date") == today]
    out["kids"][cid] = [{
        "part": m.get("part", 0) + 1, "title": m.get("title"), "extra": m.get("extra"),
        "finished_at_utc": datetime.datetime.utcfromtimestamp(m["at"] / 1000).isoformat() + "Z" if m.get("at") else None,
        "riverside_should_show": m.get("rv"), "steps_ticked": len(m.get("doneList") or []),
        "proof_checks": m.get("proof"), "finished_without_passing_proof": m.get("proofSkipped", False),
        "check_answers_disputed": [c.get("q") for c in m.get("check", []) if c.get("disputed")],
        "make_minutes": m.get("makeMins"),
        "picture_should_show": m.get("proofWant"), "what_he_says_is_in_it": m.get("about") or None,
        "live_praise": m.get("praise") or None, "live_next_step": m.get("next") or None,
        "image_file": img_file(m, i),
    } for i, m in enumerate(todays)]
print(json.dumps(out, indent=1))
