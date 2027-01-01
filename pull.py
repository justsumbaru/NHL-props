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
    return tuple(f"{y}{y + 1}" for y in (start, start - 1, start - 2))


def team_players():
    """Current skaters of every team, with this season's games and ice time."""
    skaters = []
    for row in get(f"{WEB}/standings/now")["standings"]:
        team = row["teamAbbrev"]["default"]
        roster = get(f"{WEB}/roster/{team}/current")
        current = {p["id"] for group in ("forwards", "defensemen") for p in roster.get(group, [])}
        for r in get(f"{WEB}/club-stats/{team}/now").get("skaters", []):
            if r["playerId"] not in current or not r.get("gamesPlayed"):
                continue
            skaters.append({"id": r["playerId"], "team": team, "pos": r["positionCode"],
                            "name": f'{r["firstName"]["default"]} {r["lastName"]["default"]}',
                            "gp": r["gamesPlayed"], "toi": r.get("avgTimeOnIcePerGame", 0)})
    return skaters


def mark_groups(players):
    """Lines aren't published: estimate top 9 forwards by ice time, power play by power play points."""
    for team in {p["team"] for p in players}:
        mates = [p for p in players if p["team"] == team]
        regulars = [p for p in mates if p["gp"] >= 5]
        top9 = sorted((p for p in regulars if p["pos"] != "D"), key=lambda p: -p["toi"])[:9]
        pp = sorted(regulars, key=lambda p: (-p["ppp"], -p["toi"]))[:10]
        for p in mates:
            p["top9"], p["pp"] = p in top9, p in pp


def logs(pid, seasons):
    out = []
    for season, kind in [(s, k) for s in seasons for k in (2, 3)]:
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
    skaters = team_players()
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

    total = len(players) + failed
    if not players or failed > total * 0.05:
        sys.exit(f"Too many failures ({failed} of {total}); keeping the last good page.")
    upcoming, games = schedule(today)
    os.makedirs("site", exist_ok=True)
    with open("site/data.json", "w") as f:
        json.dump({"updated": datetime.datetime.now(datetime.timezone.utc).isoformat(),
                   "season": seasons[0], "seasons": seasons, "next": upcoming, "games": games,
                   "players": players}, f, separators=(",", ":"))
    print(f"{len(players)} skaters, {failed} skipped")


if __name__ == "__main__":
    main()
