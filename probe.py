import urllib.request
B = "https://api.nhle.com/stats/rest/en/"
S = "seasonId%3D20262027%20and%20gameTypeId%3D2"
R = "gameTypeId%3D2%20and%20seasonId%3C%3D20262027%20and%20seasonId%3E%3D20262027"
tests = [f"{k}?{q}" for k in ("skater/timeonice", "skater/summary", "goalie/summary")
         for q in (f"cayenneExp={S}", f"cayenneExp={R}", f"limit=100&cayenneExp={R}",
                   f"isAggregate=false&isGame=false&start=0&limit=100&cayenneExp={R}")]
tests += ["season", "componentSeason"]
for t in tests:
    try:
        with urllib.request.urlopen(urllib.request.Request(B + t, headers={"User-Agent": "nhl-props-personal"}), timeout=30) as r:
            print("OK", t, r.read()[:700])
    except Exception as e:
        print("NO", t, e, getattr(e, "read", lambda: b"")()[:200])
for t in ("roster/EDM/current", "player/8478402/game-log/20262027/2", "club-stats/EDM/now"):
    try:
        with urllib.request.urlopen(urllib.request.Request("https://api-web.nhle.com/v1/" + t, headers={"User-Agent": "nhl-props-personal"}), timeout=30) as r:
            print("OK", t, r.read()[:900])
    except Exception as e:
        print("NO", t, e)
