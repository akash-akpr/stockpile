// Finished runs, for the page's "Your stats" (worker/README.md "Finished runs").
//
//   POST /api/run   the page sends each finished run once, as a beacon. Kept in the D1 database
//                   (binding DB, table runs: worker/migrations).
//   POST /api/runs  {"u": player ID} returns that player's history: every run's total, and their best
//                   and worst picks. The ID is in the body, not the address, because it is all
//                   that's needed to read a history. An unknown ID gets an empty one.
//
// A run carries the page's random player and game IDs and the companies matched, never the text
// typed, a cookie or an IP. The numbers are the page's own and are only checked for shape and that
// they add up, so they are fine for a player's own history but not for a ranking.
import { latestDay, validDay, ROUNDS, EPOCH } from './puzzle.js';

const ORIGIN = 'https://stockpilegame.app';
const MAX_BYTES = 64 * 1024; // what a browser lets a beacon carry
const START = 10000; // as in src/index.html
const LATE_MS = 3 * 864e5; // a run may finish after its day ends, but not days later

const is = (v, re) => typeof v === 'string' && re.test(v);
const int = (v, lo, hi) => Number.isInteger(v) && v >= lo && v <= hi;
const real = (v, lo, hi) => Number.isFinite(v) && v >= lo && v <= hi;
const goodPick = p => Array.isArray(p) && p.length === 6
  && is(p[0], /^[A-Z0-9.\-]{1,12}$/) && is(p[1], /^[^\u0000-\u001f\u007f-\u009f]{1,80}$/)
  && real(p[2], -1, 1e4) && int(p[3], 1, 3) && int(p[4], -1e8, 1e8) && real(p[5], 0, 60);

// The run as a table row, or null if anything about it is off.
export function parse(body, now = Date.now()) {
  let e;
  try { e = JSON.parse(body); } catch { return null; }
  if (!e || typeof e !== 'object') return null;
  if (!is(e.u, /^[0-9a-f]{16}$/) || !is(e.gm, /^[0-9a-f]{16}$/) || !is(e.m, /^[dv]$/) || !is(e.per, /^[\w-]{1,24}$/)) return null;
  if (![e.day, e.a, e.z].every(d => typeof d === 'string' && validDay(d))) return null;
  if (e.day < EPOCH || e.day > latestDay(now) || Date.parse(e.day) < now - LATE_MS) return null;
  if (!int(e.bank, 0, 1e8) || !int(e.broke, 0, ROUNDS) || (e.broke > 0) !== (e.bank === 0)) return null;
  if (!Array.isArray(e.rounds) || e.rounds.length !== (e.broke || ROUNDS)) return null;
  let sum = START;
  for (const r of e.rounds) {
    if (!Array.isArray(r) || r.length !== 2 || !is(r[0], /^[\w-]{1,48}$/) || !Array.isArray(r[1]) || !r[1].every(goodPick)) return null;
    for (const p of r[1]) sum += p[4];
  }
  if (sum !== e.bank) return null;
  return { game: e.gm, player: e.u, mode: e.m, day: e.day, per: e.per, per_start: e.a, per_end: e.z,
    bank: e.bank, broke: e.broke, rounds: JSON.stringify(e.rounds), partial: 0, at: now };
}

const COLS = ['game', 'player', 'mode', 'day', 'per', 'per_start', 'per_end', 'bank', 'broke', 'rounds', 'partial', 'at'];

// A player's picks from complete runs, one row per company: the time it paid most (or least).
// In SQLite, the other columns of a MAX or MIN query come from the row that has it.
const picks = (fn, dir, n) => `SELECT p.value ->> 0 AS tk, p.value ->> 1 AS name, p.value ->> 2 AS ret, p.value ->> 3 AS lev,
    ${fn}(p.value ->> 4) AS amt, r.mode, r.day, r.per
  FROM runs r, json_each(r.rounds) c, json_each(c.value, '$[1]') p
  WHERE r.player = ? AND r.partial = 0 GROUP BY tk ORDER BY amt ${dir}, r.at LIMIT ${n}`;

async function history(u, env) {
  const [runs, best, worst] = await env.DB.batch([
    env.DB.prepare('SELECT mode, day, per, bank, broke, partial FROM runs WHERE player = ? ORDER BY at DESC LIMIT 5000').bind(u),
    env.DB.prepare(picks('MAX', 'DESC', 5)).bind(u),
    env.DB.prepare(picks('MIN', 'ASC', 1)).bind(u),
  ]);
  return { runs: runs.results, best: best.results.filter(p => p.amt > 0), worst: worst.results.filter(p => p.amt < 0) };
}

export async function handle(req, env, now = Date.now()) {
  const reply = status => new Response(null, { status });
  if (req.method !== 'POST') return new Response(null, { status: 405, headers: { Allow: 'POST' } });
  const origin = req.headers.get('Origin');
  if (origin && origin !== ORIGIN) return reply(403);
  if (+req.headers.get('Content-Length') > MAX_BYTES) return reply(413);
  const body = await req.text();
  if (body.length > MAX_BYTES) return reply(413);
  if (new URL(req.url).pathname === '/api/runs') {
    let u;
    try { u = JSON.parse(body).u; } catch { return reply(400); }
    if (!is(u, /^[0-9a-f]{16}$/)) return reply(400);
    if (!env.DB) return reply(503);
    try { return Response.json(await history(u, env), { headers: { 'cache-control': 'no-store', 'x-content-type-options': 'nosniff' } }); } catch { return reply(503); }
  }
  const run = parse(body, now);
  if (!run) return reply(400);
  if (!env.DB) return reply(503);
  try {
    // OR IGNORE: the same game sent twice, or a second Daily for the same date, changes nothing.
    await env.DB.prepare(`INSERT OR IGNORE INTO runs (${COLS.join(', ')}) VALUES (${COLS.map(() => '?').join(', ')})`)
      .bind(...COLS.map(c => run[c])).run();
  } catch { return reply(503); }
  return reply(204);
}
