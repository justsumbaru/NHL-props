import json, time, urllib.request
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0 Safari/537.36"
def get(name, url, extra={}):
    t = time.time()
    try:
        req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json", **extra})
        with urllib.request.urlopen(req, timeout=30) as r:
            body = r.read()
        print("OK", name, len(body), round(time.time() - t, 1), flush=True)
        return json.loads(body)
    except Exception as e:
        print("FAIL", name, repr(e)[:200], flush=True)

nba = {"Referer": "https://www.nba.com/", "Origin": "https://www.nba.com"}
d = get("stats 1Q logs", "https://stats.nba.com/stats/playergamelogs?Season=2025-26&SeasonType=Regular+Season&Period=1", nba)
if d:
    rs = d["resultSets"][0]; print(rs["headers"][:40], len(rs["rowSet"]), rs["rowSet"][0][:40])
d = get("cdn schedule", "https://cdn.nba.com/static/json/staticData/scheduleLeagueV2.json", nba)
if d: print(d["leagueSchedule"]["seasonYear"])
d = get("cdn pbp 2024", "https://cdn.nba.com/static/json/liveData/playbyplay/playbyplay_0022400001.json", nba)
if d: print(json.dumps(d["game"]["actions"][5:9])[:900])
d = get("espn scoreboard", "https://site.api.espn.com/apis/site/v2/sports/basketball/nba/scoreboard?dates=20260110")
if d:
    ev = d["events"][0]["id"]
    s = get("espn summary", f"https://site.api.espn.com/apis/site/v2/sports/basketball/nba/summary?event={ev}")
    if s:
        print(len(s["plays"]))
        for p in s["plays"][:40]:
            if p.get("scoringPlay") or "rebound" in p["type"]["text"].lower():
                print(json.dumps({k: p.get(k) for k in ("type", "text", "scoreValue", "period", "participants")})[:400])
