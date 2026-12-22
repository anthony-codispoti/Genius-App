"""Nightly Genius App check: python3 -I tools/mission_check.py [--date YYYY-MM-DD]
Read-only on the app data. Prints JSON for gio and valentino (America/New_York):
  kids.<id>              Missions finished today (compare Gio's with Riverside, look at Valentino's art)
  report.<id>.sessions_today    reading/math sessions today, with effort signals
  report.<id>.recent_missions / recent_sessions   the 4 days before today, so work that
      reached the cloud after its own nightly check still gets reported once
  report.<id>.usual      averages of the 14 days before today, to compare with
Art pictures saved with a Mission are written to mission_images/ (image_file)."""
import json, urllib.request, datetime, base64, os, sys, statistics
from zoneinfo import ZoneInfo

URL = "https://dtcsjhxfnjxnfeyfeeaj.supabase.co/rest/v1/child_state?child_id=eq.{}&select=state"
KEY = "sb_publishable_-Nct9kceaJsPAlZ8jhStGw_EujErrUK"
NY = ZoneInfo("America/New_York")
FMT = "%a %b %d %Y"
SKIM_WPM = {"gio": 380, "valentino": 300}  # same limits as weekly_report.py
LEFT_OPEN = 1800  # a question "open" over 30 min was left open, not thought about

if "--date" in sys.argv:
    day = datetime.date.fromisoformat(sys.argv[sys.argv.index("--date") + 1])
else:
    day = datetime.datetime.now(NY).date()
today = day.strftime(FMT)


def d(x):
    return datetime.datetime.strptime(x["date"], FMT).date()


def clock(ms):
    return datetime.datetime.fromtimestamp(ms / 1000, NY).strftime("%-I:%M %p") if ms else None


def pct(c, t):
    return round(100 * c / t) if t else None


def mission(cid, m, i):
    img = None
    a = m.get("artImage")
    if a and "," in a:
        os.makedirs("mission_images", exist_ok=True)
        img = os.path.abspath(f"mission_images/{cid}-part{m.get('part', 0) + 1}-{i}.png")
        with open(img, "wb") as f:
            f.write(base64.b64decode(a.split(",", 1)[1]))
    chk, proof = m.get("check", []), m.get("proof") or []
    sig = []
    rs, w = m.get("readSecs"), m.get("words")
    wpm = round(w / (rs / 60)) if rs and w and rs < 2 * LEFT_OPEN else None
    if wpm and wpm > SKIM_WPM[cid]:
        sig.append(f"read the text at {wpm} words a minute: likely skimmed")
    gaps = [round((b["at"] - a_["at"]) / 1000) for a_, b in zip(proof, proof[1:]) if a_.get("at") and b.get("at")]
    quick = [g for g in gaps if g < 20]
    if quick:
        sig.append(f"re-sent the picture {len(quick)} time(s) within 20 seconds of a 'not yet', too fast to have fixed anything")
    if m.get("parentOk"):
        sig.append("the picture check did not pass, but a parent looked and finished it with the PIN")
    elif m.get("proofSkipped"):
        sig.append("finished without passing the picture check")
    if m.get("focusLeaves"):
        sig.append(f"left the app {m['focusLeaves']} time(s), {m.get('focusAwaySecs', 0)} seconds in all, during the reading and questions")
    return {
        "date": m["date"], "part": m.get("part", 0) + 1, "title": m.get("title"), "extra": m.get("extra"),
        "finished_at_ny": clock(m.get("at")),
        "riverside_should_show": m.get("rv"), "steps_ticked": len(m.get("doneList") or []),
        "proof_checks": proof, "finished_without_passing_proof": bool(m.get("proofSkipped")) and not m.get("parentOk"),
        "parent_approved_with_pin": bool(m.get("parentOk")),
        "check_questions_right_first_try": f"{sum(bool(c.get('correct')) and c.get('tries') == 1 for c in chk)}/{len(chk)}",
        "check_answers_disputed": [c.get("q") for c in chk if c.get("disputed")],
        "reading_words_per_minute": wpm, "make_minutes": m.get("makeMins"),
        "asked_for_help": [x.get("q") for x in m.get("help") or []],
        "picture_should_show": m.get("proofWant"), "what_he_says_is_in_it": m.get("about") or None,
        "live_praise": m.get("praise") or None, "live_next_step": m.get("next") or None,
        "image_file": img, "effort_signals": sig,
    }


def session(cid, h):
    qs = h.get("questions", [])
    mc = [q for q in qs if q.get("type") != "math" and q.get("choices")]
    math = [q for q in qs if q.get("type") == "math"]
    miss = [q for q in mc if not q.get("correct")]
    sig = []
    c, t = h.get("rC", 0), h.get("rT", 0)
    if t >= 6 and c / t <= 0.35:
        sig.append(f"reading {c}/{t} on the first pick: about what blind guessing gets (1 in 4)")
    fast = [q for q in mc if q.get("firstSecs") is not None and q["firstSecs"] < 8]
    if len(fast) >= 3:
        sig.append(f"picked an answer in under 8 seconds on {len(fast)} of {len(mc)} reading questions")
    # After the first wrong pick: time between the remaining taps. Under a second
    # means tapping through what is left, not reading it.
    def mashed(q):
        p = q.get("picks")
        if p:  # every pick timed (app v2026-12-19a on); the gap after pick 1 holds the reread, so skip it
            gaps = [b - a for a, b in zip(p[1:], p[2:]) if a is not None and b is not None]
            return bool(gaps) and min(gaps) < 1.5
        return ((q.get("tries") or 0) >= 3 and q.get("firstSecs") is not None and q.get("secs") is not None
                and (q["secs"] - q["firstSecs"]) / (q["tries"] - 2) < 1.5)
    mash = [q for q in miss if mashed(q)]
    if len(mash) >= 2:
        sig.append(f"after a miss, tapped through the remaining choices about a second apart or faster on {len(mash)} questions")
    if "rereadRefreshes" in h:
        if h["rereadRefreshes"]:
            sig.append(f"refreshed the page {h['rereadRefreshes']} time(s) during a 'read this part again' step (it no longer skips it)")
    else:
        skipped = [q for q in miss if not q.get("reread")]
        if len(skipped) >= 2:
            sig.append(f"{len(skipped)} of {len(miss)} 'read this part again' steps were skipped (old app version: a page refresh did that)")
    wpm = round(h["storyWords"] / (h["storySeconds"] / 60)) if h.get("storySeconds") and h.get("storyWords") else None
    if wpm and wpm > SKIM_WPM[cid]:
        sig.append(f"read the story at {wpm} words a minute: likely skimmed")
    away = sum(q.get("awaySecs") or 0 for q in qs)
    if away >= 60:
        sig.append(f"app was in the background {round(away / 60, 1)} min during questions")
    if h.get("focusLeaves"):
        sig.append(f"left the app {h['focusLeaves']} time(s), {h.get('focusAwaySecs', 0)} seconds in all")
    # Only right answers: on a miss the clock can include the reread or a refresh.
    ok = [q["firstSecs"] for q in mc if q.get("correct") and q.get("firstSecs") is not None and q["firstSecs"] < LEFT_OPEN]
    slow = [s for s in ok if s > 120]
    if len(slow) >= 2:
        sig.append(f"sat over 2 minutes before answering on {len(slow)} questions he got right: maybe drifting, maybe rereading")
    return {
        "date": h["date"], "finished_at_ny": clock(h.get("at")), "score": f"{h.get('score')}/{h.get('total')}",
        "reading_first_pick": f"{c}/{t}", "math_right": f"{h.get('mC', 0)}/{h.get('mT', 0)}",
        "math_without_hints": f"{sum(bool(q.get('correct')) and not q.get('hintsUsed') for q in math)}/{len(math)}",
        "story_words_per_minute": wpm, "typical_seconds_on_right_answers": round(statistics.median(ok)) if ok else None,
        "minutes_app_in_background": round(away / 60, 1), "times_left_app": h.get("focusLeaves"),
        "page_refreshes": h.get("refreshes"), "effort_signals": sig,
    }


def parts_total():
    """How many Mission parts exist per child, counted from the app itself."""
    app = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "index.html"), encoding="utf-8").read()
    block = app[app.index("const MISSION_SERIES={"):app.index("const MISSION_SCREENS=")]
    val, gio = block.split("\n  gio:{id:", 1)
    return {"valentino": val.count("\n      {title:"), "gio": gio.count("\n      {title:")}


def missions_left(cid, log):
    return PARTS[cid] - max((m.get("part", 0) + 1 for m in log), default=0)


PARTS = parts_total()
out = {"date": today, "kids": {}, "report": {}}
for cid in ("gio", "valentino"):
    req = urllib.request.Request(URL.format(cid), headers={"apikey": KEY, "Authorization": "Bearer " + KEY})
    st = json.load(urllib.request.urlopen(req, timeout=60))[0]["state"]
    ms, hs = st.get("missionLog", []), st.get("sessionHistory", [])
    ago = lambda x: (day - d(x)).days
    prior = [h for h in hs if 1 <= ago(h) <= 14 and h.get("v") == 2]
    out["kids"][cid] = [mission(cid, m, i) for i, m in enumerate(ms) if ago(m) == 0]
    last = lambda xs: max((d(x) for x in xs if ago(x) >= 0), default=None)
    lm, ls = last(ms), last(hs)
    out["report"][cid] = {
        "stories_turned_off_by_parent": bool(st.get("storiesOff")),  # then no reading/math is expected
        "reading_math_status": "turned off by Dad, Missions only: a day without reading/math is expected, not a miss" if st.get("storiesOff") else "on",
        "reading_level": st.get("readingLevel"), "math_level": st.get("mathLevel"),
        "missions_left": missions_left(cid, ms),  # more are written automatically by the Mac task genius-mission-writer
        "last_mission": lm.strftime(FMT) if lm else None, "days_since_mission": (day - lm).days if lm else None,
        "last_reading_math_session": ls.strftime(FMT) if ls else None, "days_since_session": (day - ls).days if ls else None,
        "sessions_today": [session(cid, h) for h in hs if ago(h) == 0],
        "recent_missions": [mission(cid, m, f"recent{i}") for i, m in enumerate(ms) if 1 <= ago(m) <= 4],
        "recent_sessions": [session(cid, h) for h in hs if 1 <= ago(h) <= 4],
        "usual": {"sessions": len(prior), "reading_first_pick_pct": pct(sum(h.get("rC", 0) for h in prior), sum(h.get("rT", 0) for h in prior)),
                  "math_right_pct": pct(sum(h.get("mC", 0) for h in prior), sum(h.get("mT", 0) for h in prior))},
    }
print(json.dumps(out, indent=1))
