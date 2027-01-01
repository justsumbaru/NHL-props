const $ = (id) => document.getElementById(id);
const state = { stat: 'shots', range: 'l10', venue: 'all', lines: {} }; // lines you've moved, by player and stat
let data;
const value = (g) => state.stat === 'shots' ? g[3] : state.stat === 'goals' ? g[4] : g[4] + g[5];
const hitRate = (list, line) => list.length ? 100 * list.filter((g) => value(g) > line).length / list.length : null;

// Starting line: half a step under the player's median this season, so it matches his usual output.
function usualLine(p) {
  const values = p.games.filter((g) => g[6] === data.season).map(value).sort((a, b) => a - b);
  if (!values.length) return 0.5;
  const mid = values.length / 2;
  const median = values.length % 2 ? values[Math.floor(mid)] : (values[mid - 1] + values[mid]) / 2;
  return Math.max(0.5, Math.floor(median) - 0.5);
}
const lineFor = (p) => state.lines[p.id + state.stat] ?? usualLine(p);
const pct = (x) => x === null ? '-' : Math.round(x) + '%';
// "2026-12-28" -> "Dec 28", read at noon so the day never shifts with the time zone.
const day = (iso, extra) => new Date(iso + 'T12:00:00').toLocaleDateString('en-US', { month: 'short', day: 'numeric', ...extra });
function option(value, text) { const o = document.createElement('option'); o.value = value; o.textContent = text; return o; }

function buttons(id, items, key, label) {
  $(id).replaceChildren(...items.map(([v, text]) => {
    const b = document.createElement('button');
    b.textContent = label ? label(v, text) : text;
    b.style.whiteSpace = 'pre-line';
    b.setAttribute('aria-pressed', state[key] === v);
    b.onclick = () => { state[key] = v; render(); };
    return b;
  }));
}

// The game picked in the menu wins over the team's next game.
function gameFor(team) {
  const g = (data.games || [])[$('game').value === '' ? -1 : +$('game').value];
  if (!g || (g.home !== team && g.away !== team)) {
    const onDate = (data.games || []).find((x) => x.date === $('date').value && (x.home === team || x.away === team));
    return onDate ? context(onDate, team) : data.next[team];
  }
  return context(g, team);
}
const context = (g, team) => ({ opp: g.home === team ? g.away : g.home, venue: g.home === team ? 'H' : 'A', start: g.start });
const time = (start) => new Date(start).toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' });

function fillGames() {
  const date = $('date').value;
  const options = (data.games || []).map((g, i) => ({ g, i })).filter(({ g }) => date === '' || g.date === date)
    .map(({ g, i }) => option(String(i), g.away + ' at ' + g.home + ' · ' + time(g.start)));
  $('game').replaceChildren(option('', 'All games'), ...options);
  $('game').value = '';
}

function playingTeams() {
  const games = data.games || [];
  if ($('game').value !== '') { const g = games[+$('game').value]; return [g.away, g.home]; }
  if ($('date').value !== '') return games.filter((g) => g.date === $('date').value).flatMap((g) => [g.away, g.home]);
  return null;
}

function fillTeams() {
  const playing = playingTeams();
  const teams = [...new Set(data.players.map((p) => p.team))].filter((t) => !playing || playing.includes(t)).sort();
  $('team').replaceChildren(option('all', playing ? 'Both / all playing' : 'All teams'), ...teams.map((t) => option(t, t)));
  $('team').value = 'all';
}

// The player chart looks back to last season; only the Top 10 uses all three.
const recentGames = (p) => p.games.filter((g) => data.seasons.indexOf(g[6]) < 2);

// h2h weighs up to half (full weight at 8 meetings); the rest is 60/40 venue and season.
function estimate(p, next, line = lineFor(p), threeYears = false) {
  const games = threeYears ? p.games : recentGames(p);
  const season = threeYears ? games : games.filter((g) => g[6] === data.season);
  const h2h = games.filter((g) => next && g[2] === next.opp);
  const w = 0.5 * Math.min(h2h.length, 8) / 8;
  if (!season.length) return { chance: null, w, season, h2h };
  const atVenue = next ? season.filter((g) => g[1] === next.venue) : season;
  const venueRate = atVenue.length ? hitRate(atVenue, line) : hitRate(season, line);
  const base = w * (hitRate(h2h, line) || 0) + (1 - w) * (0.6 * venueRate + 0.4 * hitRate(season, line));
  return { chance: Math.max(1, Math.min(99, Math.round(base))), w, season, h2h };
}

// The Top 10 only counts shots picks of 3 or more (over 2.5). The player chart keeps the usual line.
const topLine = (p) => state.stat === 'shots' ? Math.max(2.5, lineFor(p)) : lineFor(p);

function renderTop() {
  const date = $('date').value || [...new Set((data.games || []).map((g) => g.date))].sort()[0];
  const picks = [];
  for (const g of (data.games || []).filter((x) => x.date === date)) {
    for (const team of [g.home, g.away]) {
      const next = context(g, team);
      for (const p of data.players.filter((x) => x.team === team)) {
        const { chance, season, h2h } = estimate(p, next, topLine(p), true);
        if (p.games.filter((g) => g[6] === data.season).length >= 10) picks.push({ p, next, chance, season, h2h });
      }
    }
  }
  // Best h2h hit rate first, then % chance. Under 3 meetings is too thin to lead, so those go last.
  const rank = (x) => x.h2h.length >= 3 ? hitRate(x.h2h, topLine(x.p)) : -1;
  picks.sort((a, b) => rank(b) - rank(a) || b.chance - a.chance || b.h2h.length - a.h2h.length);
  $('topTitle').textContent = 'Top 10 ' + state.stat + (date ? ', ' + day(date) : '');
  $('top').replaceChildren(...picks.slice(0, 10).map((x, i) => {
    const b = document.createElement('button');
    b.textContent = (i + 1) + '. ' + x.p.name + ' (' + x.p.team + (x.next.venue === 'H' ? ' vs ' : ' at ') + x.next.opp + ') · H2H ' + pct(hitRate(x.h2h, topLine(x.p))) + ' in ' + x.h2h.length +
      '\nOver ' + topLine(x.p) + ' · Chance ' + x.chance + '% · 3 seasons ' + pct(hitRate(x.season, topLine(x.p)));
    b.onclick = () => {
      $('date').value = date; fillGames(); fillTeams(); $('group').value = 'all'; fillPlayers();
      // Open the chart on the same line the pick was listed at.
      if (topLine(x.p) !== lineFor(x.p)) state.lines[x.p.id + state.stat] = topLine(x.p);
      $('player').value = x.p.id; render();
      $('matchup').scrollIntoView({ behavior: 'smooth', block: 'center' });
    };
    return b;
  }));
  if (!picks.length) $('top').textContent = 'No games listed.';
}

function fillPlayers() {
  const team = $('team').value, group = $('group').value;
  const playing = playingTeams();
  const list = data.players.filter((p) => (!playing || playing.includes(p.team)) && (team === 'all' || p.team === team) && (group === 'all' || p[group]))
    .sort((a, b) => (group === 'top9' ? a.team.localeCompare(b.team) : 0) || a.name.localeCompare(b.name));
  const entry = (p) => option(p.id, p.name + ' (' + p.team + ')');
  // Top 9 forwards is listed under a heading for each team.
  $('player').replaceChildren(...(group !== 'top9' ? list.map(entry) : [...new Set(list.map((p) => p.team))].map((t) => {
    const heading = document.createElement('optgroup');
    heading.label = t;
    heading.append(...list.filter((p) => p.team === t).map(entry));
    return heading;
  })));
}

function render() {
  renderTop();
  const p = data.players.find((x) => x.id == $('player').value);
  if (!p) return;
  const line = lineFor(p);
  const next = gameFor(p.team);
  const opp = next ? next.opp : null;
  const season = p.games.filter((g) => g[6] === data.season);
  const h2h = recentGames(p).filter((g) => g[2] === opp);
  const sets = { season, h2h, l5: season.slice(0, 5), l10: season.slice(0, 10), l20: season.slice(0, 20) };
  const byVenue = (list) => list.filter((g) => state.venue === 'all' || g[1] === state.venue);

  const { chance, w } = estimate(p, next);

  $('matchup').textContent = next
    ? p.name + ' ' + (next.venue === 'H' ? 'vs ' : 'at ') + opp + ' · ' + new Date(next.start).toLocaleString([], { month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit' })
    : p.name + ': no game on the schedule this week';
  $('chance').textContent = chance === null ? '-' : chance + '%';
  $('why').textContent = 'Estimated chance of over ' + line + ' ' + state.stat + '. H2H: ' + h2h.length + ' meetings, ' + Math.round(w * 100) + '% weight.';
  $('lineText').textContent = 'Line: ' + line;

  const shown = byVenue(sets[state.range]).slice().reverse();
  const max = Math.max(line + 1, ...shown.map(value));
  const bars = shown.map((g) => {
    const d = document.createElement('div'), v = value(g);
    d.style.height = Math.max(8, 180 * v / max) + 'px';
    d.style.background = v > line ? '#3ddc97' : v === line ? '#f0b64a' : '#8a8f98';
    const info = day(g[0], { year: 'numeric' }) + ' ' + (g[1] === 'A' ? 'at ' : 'vs ') + g[2] + (g[7] === 3 ? ' (playoffs)' : '') +
      ' · ' + g[3] + ' shots, ' + g[4] + ' goals, ' + g[5] + ' assists';
    d.setAttribute('role', 'button');
    d.setAttribute('aria-label', info);
    d.tabIndex = 0;
    d.onclick = () => {
      bars.forEach((b) => { b.className = ''; });
      d.className = 'picked';
      $('detail').textContent = info;
    };
    if (shown.length <= 10) {
      // Value sits just above the bar; the date sits inside the foot of the column.
      const height = Math.max(8, 180 * v / max);
      const number = document.createElement('span'), date = document.createElement('span');
      number.textContent = v;
      number.style.bottom = Math.max(height, 28) + 2 + 'px';
      date.className = 'date';
      date.textContent = day(g[0]).replace(' ', '\n');
      date.style.color = height >= 28 ? '#0e0f11' : '#f2f3f5';
      d.replaceChildren(number, date);
    }
    return d;
  });
  const mark = document.createElement('span');
  mark.id = 'line';
  mark.style.bottom = 180 * line / max + 'px';
  $('chart').replaceChildren(...bars, mark);
  $('detail').textContent = shown.length ? 'Tap a bar to see the game.' : 'No games match.';
  const hits = shown.filter((g) => value(g) > line).length;
  $('caption').textContent = 'Over in ' + hits + ' of ' + shown.length + ' (oldest to newest)';

  buttons('stats', [['shots', 'Shots'], ['points', 'Points'], ['goals', 'Goals']], 'stat');
  buttons('ranges', [['season', 'Season'], ['h2h', 'H2H'], ['l5', 'L5'], ['l10', 'L10'], ['l20', 'L20']], 'range',
    (id, text) => text + '\n' + pct(hitRate(byVenue(sets[id]), line)));
  buttons('venues', [['all', 'All'], ['H', 'Home'], ['A', 'Away']], 'venue');
}

fetch('data.json', { cache: 'no-store' }).then((r) => r.json()).then((d) => {
  data = d;
  $('updated').textContent = 'Updated ' + new Date(d.updated).toLocaleString();
  const dates = [...new Set((d.games || []).map((g) => g.date))].sort();
  const label = (day) => new Date(day + 'T12:00:00').toLocaleDateString([], { weekday: 'short', month: 'short', day: 'numeric' });
  $('date').replaceChildren(option('', 'All dates'), ...dates.map((day) => option(day, label(day))));
  $('date').value = '';
  fillGames();
  fillTeams();
  const refresh = () => { fillPlayers(); render(); };
  $('team').onchange = $('group').onchange = refresh;
  $('date').onchange = () => { fillGames(); fillTeams(); refresh(); };
  $('game').onchange = () => { fillTeams(); refresh(); };
  $('player').onchange = render;
  const move = (step) => () => {
    const p = data.players.find((x) => x.id == $('player').value);
    if (!p) return;
    state.lines[p.id + state.stat] = Math.min(10, Math.max(0.5, lineFor(p) + step));
    render();
  };
  $('down').onclick = move(-0.5);
  $('up').onclick = move(0.5);
  refresh();
}).catch((e) => { $('updated').textContent = 'Could not load data: ' + e.message; });
