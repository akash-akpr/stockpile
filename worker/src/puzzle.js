// Puzzle data for the page, so it never carries the whole answer key
// (docs/roadmap.md "Keep the answer key out of the page").
//
//   GET /api/day/<YYYY-MM-DD>  that date's Daily rounds, once the date has started somewhere
//                              on Earth (UTC+14). The Worker never hands out a future day.
//                              (The GitHub repo is public and still holds the full key and
//                              schedule: see docs/roadmap.md "Keep the answer key out of the page".)
//   GET /api/vault/<period>    ROUNDS Vault rounds for that period, dealt here with a fresh
//                              random seed (returned, so the page seeds its simulated crowd).
//
// The files come from the private R2 bucket (binding KEYS), written by scripts/build_keys.py
// and scripts/publish_keys.py under keys/. Nothing about the request is stored.

export const ROUNDS = 5;
export const EPOCH = '2026-12-01';
const AHEAD_MS = 14 * 3600 * 1000; // the earliest time zone, UTC+14

const json = (body, cache, status = 200) => new Response(body, {
  status,
  headers: { 'content-type': 'application/json; charset=utf-8', 'cache-control': cache, 'x-content-type-options': 'nosniff' },
});
const notFound = msg => json(JSON.stringify({ error: msg }), 'no-store', 404);

// The latest calendar date that has started anywhere: today in UTC+14.
export const latestDay = (now = Date.now()) => new Date(now + AHEAD_MS).toISOString().slice(0, 10);

export function validDay(s) {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(s)) return false;
  const d = new Date(s + 'T00:00:00Z');
  return !Number.isNaN(d.getTime()) && d.toISOString().slice(0, 10) === s;
}

// mulberry32, the page's rng().
export function rng(a) {
  return () => { a |= 0; a = a + 0x6D2B79F5 | 0; let t = Math.imul(a ^ a >>> 15, 1 | a); t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t; return ((t ^ t >>> 14) >>> 0) / 4294967296; };
}

// Deal ROUNDS Vault categories from the index ([[id, group], ...], all with enough answers),
// at most one per group; if that leaves too few, any category fills the rest. Same rule as the
// page's old vaultSet().
export function deal(cats, seed) {
  const g = rng(seed), set = [];
  let pool = cats.slice();
  while (set.length < ROUNDS && pool.length) {
    const c = pool[Math.floor(g() * pool.length)];
    set.push(c);
    pool = pool.filter(x => x !== c && !(c[1] && x[1] === c[1]));
  }
  if (set.length < ROUNDS) set.push(...cats.filter(c => !set.includes(c)).slice(0, ROUNDS - set.length));
  return set.map(c => c[0]);
}

// now and seed are for tests (tests/play.cjs pins the Vault deal); production passes neither.
export async function handle(req, env, now = Date.now(), seed = undefined) {
  if (req.method !== 'GET' && req.method !== 'HEAD') return new Response('Method not allowed', { status: 405, headers: { allow: 'GET, HEAD' } });
  if (!env.KEYS) return notFound('no data');
  const path = new URL(req.url).pathname;

  let m = path.match(/^\/api\/day\/([^/]+)$/);
  if (m) {
    const day = m[1], last = latestDay(now);
    if (!validDay(day) || day < EPOCH) return notFound('no such day');
    if (day > last) return notFound('not yet');
    const obj = await env.KEYS.get(`keys/days/${day}.json`);
    if (!obj) return notFound('no such day');
    // Recent days can still be re-published (a missed upload); older ones never change.
    const recent = new Date(last + 'T00:00:00Z') - new Date(day + 'T00:00:00Z') <= 2 * 864e5;
    return json(obj.body, recent ? 'public, max-age=300' : 'public, max-age=86400');
  }

  m = path.match(/^\/api\/vault\/([\w-]{1,24})$/);
  if (m) {
    const idx = await env.KEYS.get(`keys/vault/${m[1]}/index.json`);
    if (!idx) return notFound('no such period');
    const { period, cats } = await idx.json();
    const sd = seed === undefined ? crypto.getRandomValues(new Uint32Array(1))[0] : seed >>> 0;
    const ids = deal(cats, sd);
    const rounds = await Promise.all(ids.map(async id => {
      const o = await env.KEYS.get(`keys/vault/${m[1]}/${id}.json`);
      return o ? o.json() : null;
    }));
    if (rounds.some(r => !r)) return notFound('incomplete period');
    return json(JSON.stringify({ period, seed: sd, rounds }), 'no-store');
  }

  return notFound('not found');
}
