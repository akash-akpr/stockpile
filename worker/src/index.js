// Stockpile's Worker: usage events on /api/event, finished runs on /api/run and /api/runs (runs.js), share-link previews on /r/ (share.js), and
// puzzle data on /api/day/ and /api/vault/ (puzzle.js).
//
// Usage events. The page sends small JSON beacons to /api/event on
// stockpilegame.app (see CLAUDE.md). Each event becomes one row in Workers
// Analytics Engine. Each event carries a random player ID the page keeps in
// localStorage (u) and a random per-game ID (gm); guess events carry the text
// typed (q, at most 40 characters). No cookies and no IP are kept, and only the
// fields below are kept. Anything else is dropped.
import { handle as share } from './share.js';
import { handle as puzzle } from './puzzle.js';
import { handle as runs } from './runs.js';
import { handle as report } from './report.js';

const TYPES = new Set(['start', 'round', 'guess', 'finish', 'share', 'again', 'stats']);
const ORIGIN = 'https://stockpilegame.app';
const MAX_BYTES = 512;

const str = (v, re) => (typeof v === 'string' && re.test(v) ? v : '');
// Typed text: control characters removed, spaces collapsed, at most 40 characters.
const text = v => (typeof v === 'string' ? v.replace(/[\u0000-\u001f\u007f-\u009f]/g, ' ').replace(/\s+/g, ' ').trim().slice(0, 40) : '');
const num = (v, lo, hi) => (Number.isFinite(v) ? Math.min(hi, Math.max(lo, Math.round(v))) : 0);

export function parse(body) {
  let e;
  try { e = JSON.parse(body); } catch { return null; }
  if (!e || typeof e !== 'object' || !TYPES.has(e.t)) return null;
  return {
    t: e.t,
    u: str(e.u, /^[0-9a-f]{16}$/),
    gm: str(e.gm, /^[0-9a-f]{16}$/),
    day: str(e.day, /^\d{4}-\d{2}-\d{2}$/),
    per: str(e.per, /^[\w-]{1,24}$/),
    cat: str(e.cat, /^[\w-]{1,48}$/),
    r: num(e.r, 0, 10),
    n: num(e.n, 0, 500),
    g: num(e.g, -1e7, 1e7),
    bank: num(e.bank, 0, 1e8),
    broke: num(e.broke, 0, 10),
    d7: num(e.d7, 0, 7),
    q: e.t === 'guess' ? text(e.q) : '',
    res: str(e.res, /^(hit|ask|confirm|dup|miss|nostock|gone|letter|example)$/),
    tk: str(e.tk, /^[A-Z0-9.\-]{1,12}$/),
    s: num(e.s, 0, 600),
  };
}

export default {
  async fetch(req, env, ctx) {
    const url = new URL(req.url);
    if (url.pathname.startsWith('/r/')) return share(req, ctx);
    if (url.pathname.startsWith('/api/day/') || url.pathname.startsWith('/api/vault/')) return puzzle(req, env);
    if (url.pathname.startsWith('/api/report/')) return report(req, env);
    if (url.pathname === '/api/run' || url.pathname === '/api/runs') return runs(req, env);
    if (url.pathname !== '/api/event') return new Response('Not found', { status: 404 });
    if (req.method !== 'POST') return new Response(null, { status: 405, headers: { Allow: 'POST' } });
    const origin = req.headers.get('Origin');
    if (origin && origin !== ORIGIN) return new Response(null, { status: 403 });
    const body = await req.text();
    if (body.length > MAX_BYTES) return new Response(null, { status: 413 });
    const e = parse(body);
    if (!e) return new Response(null, { status: 400 });
    env.EVENTS.writeDataPoint({
      // Indexed by player, so sampling keeps or drops a player's events together.
      indexes: [e.u || e.t],
      blobs: [e.t, e.day, e.per, e.cat, e.u, e.gm, e.q, e.res, e.tk],
      doubles: [e.r, e.n, e.g, e.bank, e.broke, e.d7, e.s],
    });
    return new Response(null, { status: 204 });
  },
};
