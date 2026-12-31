"""Pull NHL data into site/data.json. Personal use only (see NHL terms)."""
import json, os, sys, time, datetime, urllib.error, urllib.request
from zoneinfo import ZoneInfo

WEB = "https://api-web.nhle.com/v1"


def get(url, tries=5):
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


def team_players():
    """Current roster of every team, with this season's games and ice time."""
    skaters, goalies = [], []
    for row in get(f"{WEB}/standings/now")["standings"]:
        team = row["teamAbbrev"]["default"]
        roster = get(f"{WEB}/roster/{team}/current")
        current = {p["id"] for group in ("forwards", "defensemen", "goalies") for p in roster.get(group, [])}
        stats = get(f"{WEB}/club-stats/{team}/now")
        for kind, out in (("skaters", skaters), ("goalies", goalies)):
            for r in stats.get(kind, []):
                if r["playerId"] not in current or not r.get("gamesPlayed"):
                    continue
                out.append({"id": r["playerId"], "team": team, "pos": r.get("positionCode", "G"),
                            "name": f'{r["firstName"]["default"]} {r["lastName"]["default"]}',
                            "gp": r["gamesPlayed"], "toi": r.get("avgTimeOnIcePerGame", 0)})
    return skaters, goalies


def mark_groups(players):
    """Lines aren't published: estimate top 6 by ice time, power play by power play points."""
    for team in {p["team"] for p in players}:
        mates = [p for p in players if p["team"] == team]
        regulars = [p for p in mates if p["gp"] >= 5]
        top6 = sorted((p for p in regulars if p["pos"] != "D"), key=lambda p: -p["toi"])[:6]
        pp = sorted(regulars, key=lambda p: (-p["ppp"], -p["toi"]))[:10]
        for p in mates:
            p["top6"], p["pp"] = p in top6, p in pp


def logs(pid, seasons):
    cur, prev = seasons
    out = []
    for season, kind in ((cur, 2), (cur, 3), (prev, 2), (prev, 3)):
        for g in get(f"{WEB}/player/{pid}/game-log/{season}/{kind}").get("gameLog", []):
            out.append(dict(g, season=season, type=kind))
    return sorted(out, key=lambda g: g["gameDate"], reverse=True)


def schedule(today):
    """Return each team's next game, and every unplayed game this week by date."""
    upcoming, listed = {}, []
    for day in get(f"{WEB}/schedule/{today.isoformat()}").get("gameWeek", []):
        for g in day["games"]:
            if g.get("gameState") in ("OFF", "FINAL"):
                continue
            home, away = g["homeTeam"]["abbrev"], g["awayTeam"]["abbrev"]
            listed.append({"date": day["date"], "home": home, "away": away, "start": g["startTimeUTC"]})
            for team, opp, venue in ((home, away, "H"), (away, home, "A")):
                upcoming.setdefault(team, {"opp": opp, "venue": venue, "start": g["startTimeUTC"]})
    return upcoming, listed


def main():
    today = datetime.datetime.now(ZoneInfo("America/Edmonton")).date()
    seasons = season_ids(today)
    players, failed = [], 0
    skaters, keepers = team_players()
    for p in skaters:
        try:
            games = logs(p["id"], seasons)
            p["ppp"] = sum(g.get("powerPlayPoints", 0) for g in games
                           if g["season"] == seasons[0] and g["type"] == 2)
            # [date, venue, opponent, shots, goals, assists, season, gameType]
            p["games"] = [[g["gameDate"], "H" if g["homeRoadFlag"] == "H" else "A", g["opponentAbbrev"],
                           g["shots"], g["goals"], g["assists"], g["season"], g["type"]]
                          for g in games]
            players.append(p)
        except Exception as e:
            failed += 1
            print("skip", p["name"], repr(e), file=sys.stderr)

    mark_groups(players)

    goalies = []
    for r in keepers:
        try:
            # [date, venue, opponent, shotsAgainst, goalsAgainst, decision, season, gameType]
            games = [[g["gameDate"], "H" if g["homeRoadFlag"] == "H" else "A", g["opponentAbbrev"],
                      g["shotsAgainst"], g["goalsAgainst"], g.get("decision"), g["season"], g["type"]]
                     for g in logs(r["id"], seasons)]
            goalies.append({"id": r["id"], "name": r["name"], "team": r["team"], "games": games})
        except Exception as e:
            failed += 1
            print("skip", r["name"], repr(e), file=sys.stderr)

    total = len(players) + len(goalies) + failed
    if not players or failed > total * 0.05:
        sys.exit(f"Too many failures ({failed} of {total}); keeping the last good page.")
    upcoming, games = schedule(today)
    os.makedirs("site", exist_ok=True)
    with open("site/data.json", "w") as f:
        json.dump({"updated": datetime.datetime.now(datetime.timezone.utc).isoformat(),
                   "season": seasons[0], "next": upcoming, "games": games,
                   "players": players, "goalies": goalies}, f, separators=(",", ":"))
    print(f"{len(players)} skaters, {len(goalies)} goalies, {failed} skipped")


if __name__ == "__main__":
    main()
