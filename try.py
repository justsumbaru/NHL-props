import urllib.request, json
base="https://site.api.espn.com/apis/site/v2/sports/basketball/nba/scoreboard?"
for q in ["dates=20261201","dates=20261201&limit=400","dates=20261201-20261203","dates=20261201-20261203&limit=100","dates=202612","dates=202612&limit=100","dates=2026"]:
    try:
        with urllib.request.urlopen(urllib.request.Request(base+q,headers={"User-Agent":"Mozilla/5.0 nba-props-personal"}),timeout=30) as r:
            e=json.load(r)["events"]; print(q,len(e),e[0]["date"] if e else None,e[-1]["date"] if e else None)
    except Exception as x: print(q,x)
