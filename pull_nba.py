"""Pull NBA first-quarter numbers from ESPN into site/nba/data.json. Personal use only.

Each finished game is read once and kept in nba_cache/games.json.
"""
import json, os, sys, time, datetime, urllib.request
from concurrent.futures import ThreadPoolExecutor
from zoneinfo import ZoneInfo

API = "https://site.api.espn.com/apis/site/v2/sports/basketball/nba"
CACHE = "nba_cache/games.json"
EASTERN = ZoneInfo("America/New_York")


def get(url, tries=5):
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 nba-props-personal"})
            with urllib.request.urlopen(req, timeout=30) as r:
                return json.load(r)
        except Exception:
            if i == tries - 1:
                raise
            time.sleep(2 ** (i + 1))


def local_date(iso):
    return datetime.datetime.fromisoformat(iso.replace("Z", "+00:00")).astimezone(EASTERN).date().isoformat()


def events(start, end):
    """Scoreboard entries between two dates. ESPN takes one day at a time."""
    days = [start + datetime.timedelta(days=i) for i in range((end - start).days + 1)]
    days = [d for d in days if d.month not in (7, 8, 9)]  # no games that count
    with ThreadPoolExecutor(4) as pool:
        pages = pool.map(lambda d: get(f"{API}/scoreboard?dates={d:%Y%m%d}"), days)
        return list({e["id"]: e for page in pages for e in page.get("events", [])}.values())


def sides(event):
    return {c["homeAway"]: c for c in event["competitions"][0]["competitors"]}


def first_quarter(summary):
    """{player id: [team, points, rebounds, assists, started]} for everyone on the floor in Q1."""
    team_of, started = {}, set()
    for block in summary["boxscore"]["players"]:
        team = block["team"]["abbreviation"]
        for a in block["statistics"][0]["athletes"]:
            if a.get("didNotPlay"):
                continue
            pid = a["athlete"]["id"]
            team_of[pid] = team
            if a.get("starter"):
                started.add(pid)
    lines = {pid: [team_of[pid], 0, 0, 0, 1] for pid in started}

    def line(pid):
        if pid not in team_of:
            return None
        return lines.setdefault(pid, [team_of[pid], 0, 0, 0, 0])

    for play in summary.get("plays", []):
        if play.get("period", {}).get("number") != 1:
            continue
        who = [line(x["athlete"]["id"]) for x in play.get("participants", []) if x.get("athlete")]
        if not who or who[0] is None:
            continue
        if play.get("scoringPlay"):
            who[0][1] += play.get("scoreValue", 0)
            if len(who) > 1 and who[1] and "assist" in play.get("text", "").lower():
                who[1][3] += 1
        elif "rebound" in play.get("type", {}).get("text", "").lower():
            who[0][2] += 1
    return lines


def read_game(event):
    """One finished game, or None if its play-by-play doesn't add up to the real Q1 score."""
    try:
        s = sides(event)
        lines = first_quarter(get(f"{API}/summary?event={event['id']}"))
        for c in s.values():
            team = c["team"]["abbreviation"]
            scored = sum(v[1] for v in lines.values() if v[0] == team)
            if scored != int(c["linescores"][0]["value"]):
                print("score mismatch", event["id"], event["date"], team, scored, c["linescores"][0]["value"], file=sys.stderr)
                return None
        return {"date": local_date(event["date"]), "season": event["season"]["year"], "type": event["season"]["type"],
                "home": s["home"]["team"]["abbreviation"], "away": s["away"]["team"]["abbreviation"], "players": lines}
    except Exception as e:
        print("skip game", event["id"], repr(e), file=sys.stderr)
        return None


def main():
    today = datetime.datetime.now(EASTERN).date()
    season = today.year + 1 if today.month >= 9 else today.year  # ESPN names a season by the year it ends
    seasons = [season, season - 1, season - 2]

    teams = [t["team"] for t in get(f"{API}/teams")["sports"][0]["leagues"][0]["teams"]]
    abbrevs = {t["abbreviation"] for t in teams}

    cache = {}
    if os.path.exists(CACHE):
        with open(CACHE) as f:
            cache = json.load(f)
    cache = {k: g for k, g in cache.items() if g["season"] in seasons}

    # First run reads all three seasons; later runs only look back a couple of weeks.
    newest = max((g["date"] for g in cache.values()), default=None)
    start = (datetime.date.fromisoformat(newest) - datetime.timedelta(days=14) if newest
             else datetime.date(season - 3, 10, 1))
    todo = [e for e in events(start, today)
            if e["id"] not in cache and e["status"]["type"].get("completed")
            and e["season"]["type"] in (2, 3, 5) and e["season"]["year"] in seasons
            and all(c["team"]["abbreviation"] in abbrevs for c in sides(e).values())]
    with ThreadPoolExecutor(4) as pool:
        results = list(pool.map(read_game, todo))
    for e, g in zip(todo, results):
        if g:
            cache[e["id"]] = g
    bad = results.count(None)
    print(f"{len(todo)} new games, {bad} skipped, {len(cache)} stored")
    if not cache or bad > max(5, len(todo) * 0.1):
        sys.exit("Too many unreadable games; keeping the last good page.")
    os.makedirs("nba_cache", exist_ok=True)
    with open(CACHE, "w") as f:
        json.dump(cache, f, separators=(",", ":"))

    history, recent = {}, {}
    for g in sorted(cache.values(), key=lambda g: g["date"], reverse=True):
        for side in ("home", "away"):
            recent.setdefault(g[side], []).append(g)
        for pid, (team, pts, reb, ast, _) in g["players"].items():
            venue = "H" if team == g["home"] else "A"
            opp = g["away"] if venue == "H" else g["home"]
            # [date, venue, opponent, points, rebounds, assists, season, gameType]
            history.setdefault(pid, []).append([g["date"], venue, opp, pts, reb, ast, g["season"], g["type"]])

    players = []
    for t in teams:
        team = t["abbreviation"]
        last = recent.get(team, [])[:5]
        for a in get(f"{API}/teams/{t['id']}/roster")["athletes"]:
            games = history.get(a["id"])
            if not games:
                continue
            starts = sum(1 for g in last if g["players"].get(a["id"], [0] * 5)[4])
            starter = starts >= 3
            out = any(i.get("status") == "Out" for i in a.get("injuries", []))
            players.append({"id": int(a["id"]), "team": team, "name": a["displayName"],
                            "starter": starter, "bench": not starter, "out": out, "games": games})

    upcoming, listed = {}, []
    for e in events(today, today + datetime.timedelta(days=6)):
        if e["status"]["type"].get("completed"):
            continue
        s = sides(e)
        home, away = s["home"]["team"]["abbreviation"], s["away"]["team"]["abbreviation"]
        if home not in abbrevs or away not in abbrevs:
            continue
        listed.append({"date": local_date(e["date"]), "home": home, "away": away, "start": e["date"]})
    listed.sort(key=lambda g: g["start"])
    for g in listed:
        for team, opp, venue in ((g["home"], g["away"], "H"), (g["away"], g["home"], "A")):
            upcoming.setdefault(team, {"opp": opp, "venue": venue, "start": g["start"]})

    os.makedirs("site/nba", exist_ok=True)
    with open("site/nba/data.json", "w") as f:
        json.dump({"updated": datetime.datetime.now(datetime.timezone.utc).isoformat(), "season": season,
                   "next": upcoming, "games": listed, "players": players}, f, separators=(",", ":"))
    print(f"{len(players)} players, {len(listed)} games this week")


if __name__ == "__main__":
    main()
