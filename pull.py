"""Pull NHL data into site/data.json. Personal use only (see NHL terms)."""
import json, os, sys, time, datetime, urllib.error, urllib.parse, urllib.request
from zoneinfo import ZoneInfo

WEB = "https://api-web.nhle.com/v1"
STATS = "https://api.nhle.com/stats/rest/en"


def get(url, tries=4):
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "nhl-props-personal"})
            with urllib.request.urlopen(req, timeout=30) as r:
                data = json.load(r)
            time.sleep(0.15)
            return data
        except Exception as e:
            if isinstance(e, urllib.error.HTTPError):
                print(e.code, url, e.read()[:500], file=sys.stderr)
            if i == tries - 1:
                raise
            time.sleep(2 ** (i + 1))


def season_ids(today):
    start = today.year if today.month >= 9 else today.year - 1
    return f"{start}{start + 1}", f"{start - 1}{start}"


def summary(kind, season):
    """Read a stats report page by page."""
    rows = []
    while True:
        query = urllib.parse.urlencode({"start": len(rows), "limit": 100,
                                        "isAggregate": "false", "isGame": "false",
                                        "cayenneExp": f"gameTypeId=2 and seasonId<={season} and seasonId>={season}"},
                                       quote_via=urllib.parse.quote)
        page = get(f"{STATS}/{kind}?{query}")
        rows += page["data"]
        if not page["data"] or len(rows) >= page.get("total", 0):
            return rows


def pick_players(rows):
    """Lines aren't published, so estimate from ice time: top 6 forwards plus top 10 by power play time."""
    teams = {}
    for r in rows:
        team = r["teamAbbrevs"].split(",")[-1]
        teams.setdefault(team, []).append(r)
    picked = {}
    for team, skaters in teams.items():
        regulars = [s for s in skaters if s["gamesPlayed"] >= 5]
        forwards = sorted((s for s in regulars if s["positionCode"] != "D"),
                          key=lambda s: -s["timeOnIcePerGame"])[:6]
        pp = sorted(regulars, key=lambda s: -(s.get("ppTimeOnIcePerGame") or 0))[:10]
        for s in forwards + pp:
            picked[s["playerId"]] = {
                "id": s["playerId"], "name": s["skaterFullName"], "team": team,
                "pos": s["positionCode"], "top6": s in forwards, "pp": s in pp}
    return list(picked.values())


def logs(pid, seasons):
    cur, prev = seasons
    out = []
    for season, kind in ((cur, 2), (cur, 3), (prev, 2), (prev, 3)):
        for g in get(f"{WEB}/player/{pid}/game-log/{season}/{kind}").get("gameLog", []):
            out.append(dict(g, season=season, type=kind))
    return sorted(out, key=lambda g: g["gameDate"], reverse=True)


def next_games(today):
    upcoming = {}
    for day in get(f"{WEB}/schedule/{today.isoformat()}").get("gameWeek", []):
        for g in day["games"]:
            if g.get("gameState") in ("OFF", "FINAL"):
                continue
            home, away = g["homeTeam"]["abbrev"], g["awayTeam"]["abbrev"]
            for team, opp, venue in ((home, away, "H"), (away, home, "A")):
                upcoming.setdefault(team, {"opp": opp, "venue": venue, "start": g["startTimeUTC"]})
    return upcoming


def main():
    today = datetime.datetime.now(ZoneInfo("America/Edmonton")).date()
    seasons = season_ids(today)
    players, failed = [], 0
    chosen = pick_players(summary("skater/timeonice", seasons[0]))
    for p in chosen:
        try:
            # [date, venue, opponent, shots, goals, assists, season, gameType]
            p["games"] = [[g["gameDate"], "H" if g["homeRoadFlag"] == "H" else "A", g["opponentAbbrev"],
                           g["shots"], g["goals"], g["assists"], g["season"], g["type"]]
                          for g in logs(p["id"], seasons)]
            players.append(p)
        except Exception as e:
            failed += 1
            print("skip", p["name"], e, file=sys.stderr)

    goalies = []
    for r in summary("goalie/summary", seasons[0]):
        try:
            # [date, venue, opponent, shotsAgainst, goalsAgainst, decision, season, gameType]
            games = [[g["gameDate"], "H" if g["homeRoadFlag"] == "H" else "A", g["opponentAbbrev"],
                      g["shotsAgainst"], g["goalsAgainst"], g.get("decision"), g["season"], g["type"]]
                     for g in logs(r["playerId"], seasons)]
            goalies.append({"id": r["playerId"], "name": r["goalieFullName"],
                            "team": r["teamAbbrevs"].split(",")[-1], "games": games})
        except Exception as e:
            failed += 1
            print("skip", r.get("goalieFullName"), e, file=sys.stderr)

    total = len(players) + len(goalies) + failed
    if not players or failed > total * 0.05:
        sys.exit(f"Too many failures ({failed} of {total}); keeping the last good page.")
    os.makedirs("site", exist_ok=True)
    with open("site/data.json", "w") as f:
        json.dump({"updated": datetime.datetime.now(datetime.timezone.utc).isoformat(),
                   "season": seasons[0], "next": next_games(today),
                   "players": players, "goalies": goalies}, f, separators=(",", ":"))
    print(f"{len(players)} skaters, {len(goalies)} goalies, {failed} skipped")


if __name__ == "__main__":
    main()
