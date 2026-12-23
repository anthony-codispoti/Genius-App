"""Keeps both boys stocked with Missions. Used by the Mac scheduled task genius-mission-writer.
  python3 -I tools/missions.py status            who is low (JSON; reads the app data, never writes it)
  python3 -I tools/missions.py add KID FILE      check a JSON list of new parts, then add them to index.html
  python3 -I tools/missions.py smoke             run the app in headless Chrome with a fake database and
                                                 fake AI, and play the first unplayed-by-anyone new part
Exit code 0 = fine, 1 = problems (listed). `add` changes nothing unless every part passes."""
import datetime, html, json, os, re, shutil, subprocess, sys, tempfile, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
APP = os.path.join(HERE, "..", "index.html")
LOW = 5     # write more when this many or fewer are left (owner, Dec 21 2026); checked daily, he can do 2 a day
BATCH = 10
URL = "https://dtcsjhxfnjxnfeyfeeaj.supabase.co/rest/v1/child_state?child_id=eq.{}&select=state"
KEY = "sb_publishable_-Nct9kceaJsPAlZ8jhStGw_EujErrUK"
PIX = {"Pencil": "P", "Eraser": "E", "Brush": "R", "Line": "L", "Square": "Q", "Circle": "C", "Bucket": "B",
       "Color Picker": "V", "Move": "M", "Select": "S", "Text": "T", "Lighten/Darken": "D", "Dithering": "K",
       "Spray Paint": "O", "Gradient": None, "Hand": "H"}


def app():
    return open(APP, encoding="utf-8").read()


def blocks(s):
    a, b = s.index("const MISSION_SERIES={"), s.index("const MISSION_SCREENS=")
    g = s.index("\n  gio:{id:", a, b)
    return {"valentino": (a, g), "gio": (g, b)}


def titles(s, kid):
    a, b = blocks(s)[kid]
    return [t.replace("\\'", "'").replace('\\"', '"') for _, t in
            re.findall(r"\n      \{title:(['\"])((?:\\.|(?!\1).)*)\1", s[a:b])]


def state(kid):
    r = urllib.request.Request(URL.format(kid), headers={"apikey": KEY, "Authorization": "Bearer " + KEY})
    return json.load(urllib.request.urlopen(r, timeout=60))[0]["state"]


def status():
    s, out = app(), {}
    for kid in ("gio", "valentino"):
        log = state(kid).get("missionLog", [])
        t = titles(s, kid)
        left = len(t) - max((m.get("part", 0) + 1 for m in log), default=0)
        out[kid] = {"missions_left": left, "write_more": left <= LOW, "how_many": BATCH}
        if left <= LOW:
            out[kid]["titles_so_far"] = t
            out[kid]["last_results"] = [{
                "title": m.get("title"), "right_first_try": sum(c.get("correct", False) and c.get("tries") == 1 for c in m.get("check", [])),
                "missed": [c.get("q") for c in m.get("check", []) if not c.get("correct")],
                "make_minutes": m.get("makeMins"), "picture_tries": len(m.get("proof") or []),
                "asked_for_help": [h.get("q") for h in m.get("help") or []]} for m in log[-10:]]
    print(json.dumps(out, indent=1, ensure_ascii=False))


def norm(x):  # same matching as gradeMissionAnswer in index.html
    return " " + re.sub(r"\s+", " ", re.sub(r"[^a-z0-9 ]+", " ", str(x).lower())) + " "


def accepts(c, answer):
    ua = norm(answer)
    return any((" " + a.strip() + " " if a.startswith(" ") else a.lower()) in ua for a in c["accept"])


def article(i):
    u = f"https://support.riverside.com/api/v2/help_center/en-us/articles/{int(i)}.json"
    r = urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0"})
    body = json.load(urllib.request.urlopen(r, timeout=30))["article"]["body"]
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", body))).lower()


def check_part(kid, p, seen, last):
    bad = []
    say = bad.append
    need = {"title": str, "steps": list, "check": list, "make": str}
    need.update({"tips": list, "done": list, "proof": str, "shot": list, "rv": str, "src": list, "buttons": list} if kid == "gio"
                else {"details": list, "cause": str})
    for k, t in need.items():
        if not isinstance(p.get(k), t) or not p[k]:
            say(f"{k} missing or not a {t.__name__}")
    extra = set(p) - set(need) - ({"world"} if kid == "valentino" else set())
    if extra:
        say(f"unknown fields {sorted(extra)}")
    if bad:
        return bad
    flat = json.dumps(p, ensure_ascii=False)
    if re.search(r"[<>`\u2028\u2029]|\$\{|https?:|\*\*", flat):
        say("no HTML, backticks, ${}, web links or markdown")
    if "—" in flat or "–" in flat:
        say("no long dashes")
    if p["title"].lower() in seen:
        say("title already used")
    if len(p["title"]) > 45:
        say("title over 45 characters")

    def size(k, lo, hi, chars):
        if not lo <= len(p[k]) <= hi:
            say(f"{k}: want {lo} to {hi}, got {len(p[k])}")
        for x in p[k]:
            if not isinstance(x, str) or not 3 <= len(x) <= chars:
                say(f"{k}: each must be text of 3 to {chars} characters")
    size("steps", 4, 9, 260)
    if kid == "gio":
        size("tips", 2, 3, 200)
        size("done", 2, 5, 90)
        size("shot", 2, 5, 200)  # exact clicks to take the screenshot(s) that prove it
        told = " ".join(p["steps"] + p["tips"])
        steps = " ".join(p["steps"]).lower()
        try:
            arts = " ".join(article(i) for i in p["src"])
        except Exception as e:
            return bad + [f"could not read Help Center article {p['src']}: {e}"]
        if len(p["buttons"]) < 2:
            say("buttons: list every Riverside button, tab, panel or setting name the steps use (at least 2)")
        for b in p["buttons"]:
            if b.lower() not in steps:
                say(f"button '{b}' is listed but not in the steps")
            if b.lower() not in arts:
                say(f"button '{b}' is not in the Help Center articles given in src: wrong name, or add the right article")
    else:
        size("details", 3, 3, 120)
        told = " ".join(p["steps"] + p["details"] + [p["cause"]])
        if "Download .PNG" not in p["steps"][-1] and "Download .PNG" not in " ".join(p["steps"][-2:]):
            say("the last step must be: Click Download, then Download .PNG.")
        if "64" not in " ".join(p["steps"][:2]):
            say("the first steps must make a new 64 × 64 drawing")
        for name, key in re.findall(r"((?:[A-Z][A-Za-z]*[ /])+)Tool\b(?: \(shortcut (\w)\))?", " ".join(p["steps"])):
            tool = next((t for t in sorted(PIX, key=len, reverse=True) if name.strip().endswith(t)), None)
            if not tool:
                say(f"'{name.strip()} Tool' is not a Pixilart tool")
            elif key and PIX[tool] != key:
                say(f"wrong shortcut {key} for the {tool} Tool")
    if len(p["check"]) != 2:
        say("check: exactly 2 questions")
    for c in p["check"]:
        if not isinstance(c, dict) or set(c) != {"q", "answer", "accept"} or not c["accept"]:
            say("each check question needs q, answer and accept only")
            continue
        if not c["q"].endswith("?") or re.match(r"\s*why\b", c["q"], re.I) or re.search(r"do you (think|like|feel)|favou?rite", c["q"], re.I):
            say(f"question must be one plain fact, not a why or an opinion: {c['q']}")
        if not accepts(c, c["answer"]):
            say(f"accept words do not match the answer itself: {c['q']}")
        if any(len(a.strip()) < 3 and not a.startswith(" ") for a in c["accept"]):
            say(f"accept words under 3 letters need a space on both sides, like ' in ': {c['q']}")
        if not accepts(c, told):
            say(f"the answer is not stated in the steps, tips or details: {c['q']}")
        if accepts(c, c["q"]) and len(c["accept"]) == 1:
            say(f"the question gives its own answer away: {c['q']}")
    return bad


def add(kid, path):
    s = app()
    parts = json.load(open(path, encoding="utf-8"))
    old = titles(s, kid)
    seen, fail = {t.lower() for t in old}, 0
    if not isinstance(parts, list) or not 1 <= len(parts) <= 12:
        sys.exit("the file must be a JSON list of 1 to 12 parts")
    for i, p in enumerate(parts):
        for b in check_part(kid, p, seen, i == len(parts) - 1):
            fail = 1
            print(f"PROBLEM {i + 1}. {p.get('title')}: {b}")
        seen.add(str(p.get("title", "")).lower())
    if fail:
        print("Nothing was added. Fix these and run it again.")
        sys.exit(1)
    order = ["world", "details", "cause", "steps", "tips", "check", "make", "done", "shot", "proof", "rv"]
    js = lambda x: json.dumps(x, ensure_ascii=False)
    text = f"      // Added {datetime.date.today()} by the automatic Mission writer (tools/missions.py)\n"
    for p in parts:
        text += "      {title:" + js(p["title"]) + "".join(f",\n        {k}:{js(p[k])}" for k in order if k in p) + "},\n"
    a, b = blocks(s)[kid]
    at = s.rindex("\n    ]},", a, b) + 1
    s = s[:at] + text + s[at:]
    m = re.search(r"const APP_VERSION='v(\d{4}-\d\d-\d\d)([a-z])';", s)
    day = str(datetime.date.today())
    s = s.replace(m[0], f"const APP_VERSION='v{day}{chr(ord(m[2]) + 1) if m[1] == day else 'a'}';", 1)
    if len(titles(s, kid)) != len(old) + len(parts):
        sys.exit("part count is wrong after adding: nothing was saved")
    open(APP, "w", encoding="utf-8").write(s)
    print(f"Added {len(parts)} parts for {kid}: now {len(titles(s, kid))}. Run smoke next.")


SMOKE = r"""<script>setTimeout(async()=>{const R=[],wait=ms=>new Promise(r=>setTimeout(r,ms));let bad=0;const no=x=>{bad++;R.push('PROBLEM '+x)};try{
const ser=MISSION_SERIES[KID],i=PLAY;for(const p of ser.parts)for(const c of p.check){const r=await gradeMissionAnswer(c,c.answer,'x').catch(()=>({}));if(!r.correct)no('answer not accepted: '+c.q);}
const go=document.getElementById('missionStartBtn');if(!go)no('no Start mission button');else{
go.click();await wait(1500);if(!S.mission||S.mission.part!==i)no('part did not start: '+S.error);
if(!CALLS.some(c=>c.includes(JSON.stringify(ser.parts[i].title).slice(1,-1).replace(/"/g,'\\"'))))no('lesson prompt lacks the title');
setMission({makeStartedAt:Date.now(),doneList:missionChecklist(ser,ser.parts[i]).map((_,k)=>k)},'mission-make');
if(!document.getElementById('missionProofBtn'))no('no picture step');
S.mission.about='The picture shows it';S.mission.image={dataUrl:'data:image/png;base64,AA',mediaType:'image/png'};await checkMissionProof();await wait(1500);
if(S.screen!=='mission-done')no('did not finish: '+S.screen+' '+S.error);if(missionNextPart(S.persistedState,ser)!==i+1)no('was not saved');}
}catch(e){no(e.stack)}
const d=document.createElement('pre');d.id='RES';d.textContent='@@'+(bad?R.join('\n'):'OK '+KID+' part '+(PLAY+1)+' plays from start to finish')+'@@';document.body.append(d);},2500);</script>"""


def smoke():
    chrome = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
    s0, ok = app(), True
    for kid in ("gio", "valentino"):
        a, b = blocks(s0)[kid]
        n = len(titles(s0, kid))
        mark = s0.rfind("// Added ", a, b)
        play = s0[a:mark].count("\n      {title:") if mark > 0 else n - 1
        sid = re.search(re.escape(kid) + r":\{id:'([^']+)'", s0[a:b])[1]
        log = [{"series": sid, "part": k, "title": "x", "date": "Sun Jan 04 2026", "at": k + 1, "check": []} for k in range(play)]
        pre = """<script>localStorage.clear();localStorage.setItem('gio_anthropic_key','x');localStorage.setItem('gio_app_active_child','%s');
localStorage.setItem('%s_session_state_v1',JSON.stringify({readingLevel:5,mathLevel:5,points:0,sessionHistory:[],missionLog:%s,_savedAt:1}));
const KID='%s',PLAY=%d;window.CALLS=[];window.fetch=async(u,o)=>{u=String(u);if(u.includes('anthropic')){const q=JSON.parse(o.body),t=JSON.stringify(q.messages);CALLS.push(t);
const x=t.includes('"image"')?'{"pass":true,"praise":"Good","next":"More"}':String(q.system).includes('book editor')?'{"fixes":[]}':'Text one.\\n\\nText two.';
return new Response(JSON.stringify({content:[{type:'text',text:x}],stop_reason:'end_turn'}),{status:200});}
return new Response('[]',{status:200});};</script>""" % (kid, kid, json.dumps(log), kid, play)
        s = s0.replace("https://dtcsjhxfnjxnfeyfeeaj.supabase.co", "http://127.0.0.1:9").replace("<head>", "<head>" + pre, 1)
        assert "supabase.co" not in s, "the test page must never know the real database"
        i = s.rindex("</body>")
        t = tempfile.mkdtemp()
        f = os.path.join(t, "t.html")
        open(f, "w", encoding="utf-8").write(s[:i] + SMOKE + s[i:])
        r = subprocess.run([chrome, "--headless=new", "--disable-gpu", f"--user-data-dir={t}/p", "--host-resolver-rules=MAP * 127.0.0.1",
                            "--virtual-time-budget=20000", "--dump-dom", "file://" + f], capture_output=True, text=True, timeout=120).stdout
        shutil.rmtree(t, ignore_errors=True)
        m = re.search(r'id="RES">@@(.*?)@@', r, re.S)
        res = html.unescape(m[1]) if m else "PROBLEM the page did not load (likely a script error)"
        print(res)
        ok = ok and res.startswith("OK")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "status":
        status()
    elif cmd == "add" and len(sys.argv) == 4 and sys.argv[2] in ("gio", "valentino"):
        add(sys.argv[2], sys.argv[3])
    elif cmd == "smoke":
        smoke()
    else:
        sys.exit(__doc__)
