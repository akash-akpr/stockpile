// Checks the share-link Worker code in Node, with no Cloudflare account needed:
//   node worker/test.mjs [folder]
// Parses good and bad links, checks the preview page, draws sample cards and times them.
// Also checks /api/day/ and /api/vault/ (puzzle.js) against dist/keys, if built.
// With a folder, the sample cards are saved there as PNGs to look at.
import { writeFileSync, existsSync, readFileSync, readdirSync } from 'node:fs';
import * as puzzle from './src/puzzle.js';
import { parse, page, card, words } from './src/share.js';
import worker from './src/index.js';

const out = process.argv[2];
let fails = 0;
const ok = (name, cond, extra = '') => { if (!cond) fails++; console.log(`${cond ? 'PASS' : 'FAIL'} ${name}${cond ? '' : ' ' + extra}`); };

const samples = {
  win: 'd/12m/20261218/14820/82s/1960_-1240_3410_310_380',
  broke: 'd/12m/20261218/0/3s/-4200_-3100_-2700',
  vault: 'v/2024/20261218/31250/97s/5200_4100_6900_2300_2750',
  flat: 'v/5y/20261218/10000/40r/0_0_0_0_0',
  huge: 'd/12m/20261218/123456789/100s/9000000_9000000_9000000_9000000_9000000',
};
for (const [k, s] of Object.entries(samples)) ok(`parses ${k}`, parse(s) !== null, s);

for (const bad of ['', 'd/12m/20261218/14820/82s', 'x/12m/20261218/1/1s/1', 'd/12M/20261218/1/1s/1', 'd/12m/2026121/1/1s/1',
  'd/12m/20261318/1/1s/1', 'd/12m/20261218/-5/1s/1', 'd/12m/20261218/1/101s/1', 'd/12m/20261218/1/50x/1',
  'd/12m/20261218/1/50s/1__2', 'd/12m/20261218/1/50s/<script>', 'd/<b>/20261218/1/50s/1', 'd/12m/20261218/1/50s/1/extra'])
  ok(`rejects ${JSON.stringify(bad)}`, parse(bad) === null);

const w = words(parse(samples.win));
ok('title', w.title === 'I turned $10,000 into $14,820 on Stockpile', w.title);
ok('description', w.desc === 'Daily game, Dec 18. Beat 82% of simulated players. Can you beat it?', w.desc);
ok('broke wording', words(parse(samples.broke)).desc.includes('Out of money in round 3.'));
ok('real players wording', words(parse(samples.flat)).desc.includes('of players.'));

const html = page(parse(samples.win), '/r/' + samples.win);
ok('page has image tag', html.includes(`<meta property="og:image" content="https://stockpilegame.app/r/${samples.win}.png">`));
ok('page has large-image card', html.includes('summary_large_image'));
ok('page sends people to the game', html.includes("location.replace('/')"));

// Through the Worker's own fetch, as Cloudflare would call it.
const ctx = { waitUntil() {} };
const get = p => worker.fetch(new Request('https://stockpilegame.app' + p), {}, ctx);
let res = await get('/r/' + samples.win);
ok('GET link: 200 html', res.status === 200 && res.headers.get('content-type').startsWith('text/html'));
res = await get('/r/' + samples.win + '.png');
const png = new Uint8Array(await res.arrayBuffer());
ok('GET image: PNG', res.status === 200 && res.headers.get('content-type') === 'image/png' && png[1] === 80 && png[2] === 78 && png[3] === 71);
ok('image is small', png.length < 200000, String(png.length));
res = await get('/r/nonsense');
ok('bad link: redirect to the game', res.status === 302 && res.headers.get('location') === 'https://stockpilegame.app/');
res = await worker.fetch(new Request('https://stockpilegame.app/r/' + samples.win, { method: 'POST' }), {}, ctx);
ok('POST link: 405', res.status === 405);

// The weekly email's unsubscribe link (report.js).
{
  const K = 'ab'.repeat(24), store = new Map([['report/key', K]]);
  const KEYS = { get: async k => (store.has(k) ? { text: async () => store.get(k) } : null), put: async (k, v) => { store.set(k, v); } };
  const hit = (q, method = 'GET', e = { KEYS }) => worker.fetch(new Request('https://stockpilegame.app/api/report/unsubscribe' + q, { method }), e, ctx);
  ok('unsubscribe: wrong or missing key refused', (await hit('?k=' + 'cd'.repeat(24), 'POST')).status === 404 && (await hit('', 'POST')).status === 404 && !store.has('report/unsubscribed'));
  ok('unsubscribe: no key set yet refuses', (await hit('?k=' + K, 'POST', { KEYS: { get: async () => null } })).status === 404);
  const r = await hit('?k=' + K);
  ok('unsubscribe: opening the link only asks', r.status === 200 && (await r.text()).includes('<form method="post">') && !store.has('report/unsubscribed'));
  ok('unsubscribe: the button turns it off', (await hit('?k=' + K, 'POST')).status === 200 && store.has('report/unsubscribed'));
  ok('unsubscribe: other methods 405', (await hit('?k=' + K, 'PUT')).status === 405);
}

// Usage events: what the Worker keeps from a beacon.
const rows = [];
const env = { EVENTS: { writeDataPoint: d => rows.push(d) } };
const post = (body, origin = 'https://stockpilegame.app') => worker.fetch(new Request('https://stockpilegame.app/api/event',
  { method: 'POST', body: typeof body === 'string' ? body : JSON.stringify(body), headers: { Origin: origin } }), env, ctx);
const U = '0123456789abcdef', G = 'fedcba9876543210';
res = await post({ t: 'guess', u: U, gm: G, day: '2026-12-20', per: '12m', cat: 'semis', r: 2, q: '  nvidia\n corp ', res: 'hit', tk: 'NVDA', s: 7 });
ok('guess event: 204', res.status === 204);
const row = rows.at(-1);
ok('guess indexed by player', row.indexes[0] === U, JSON.stringify(row.indexes));
ok('guess columns', JSON.stringify(row.blobs) === JSON.stringify(['guess', '2026-12-20', '12m', 'semis', U, G, 'nvidia corp', 'hit', 'NVDA']), JSON.stringify(row.blobs));
ok('guess seconds', row.doubles[6] === 7 && row.doubles[0] === 2, JSON.stringify(row.doubles));
await post({ t: 'guess', u: 'not-an-id', gm: G, q: 'x'.repeat(80), res: 'nope', tk: '<b>' });
const junk = rows.at(-1);
ok('bad id, outcome and ticker dropped; text cut to 40', junk.blobs[4] === '' && junk.blobs[7] === '' && junk.blobs[8] === '' && junk.blobs[6].length === 40 && junk.indexes[0] === 'guess', JSON.stringify(junk));
await post({ t: 'round', u: U, q: 'should not be kept', r: 1 });
ok('typed text only kept on guess events', rows.at(-1).blobs[6] === '');
ok('unknown event: 400', (await post({ t: 'other', u: U })).status === 400);
ok('other origin: 403', (await post({ t: 'guess', u: U }, 'https://evil.example')).status === 403);

// Puzzle data: /api/day/ and /api/vault/, served from a stand-in R2 bucket over dist/keys
// (run `python3 scripts/build_keys.py` first; skipped if it hasn't been built).
{
  const keysDir = new URL('../dist/keys/', import.meta.url);
  if (!existsSync(keysDir)) console.log('SKIP puzzle tests: no dist/keys (run python3 scripts/build_keys.py)');
  else {
    const KEYS = { get: async k => { const f = new URL('../dist/' + k, import.meta.url); if (!existsSync(f)) return null; const t = readFileSync(f, 'utf8'); return { body: t, json: async () => JSON.parse(t) }; } };
    const env = { KEYS };
    const get = (p, now) => puzzle.handle(new Request('https://stockpilegame.app' + p), env, now);
    const at = s => Date.parse(s); // a UTC instant
    const days = readdirSync(new URL('days/', keysDir)).map(f => f.slice(0, 10)).sort();
    const d0 = days.find(d => d >= '2026-12-21'), next = days[days.indexOf(d0) + 1], later = days[days.indexOf(d0) + 5];
    let r = await get(`/api/day/${d0}`, at(`${d0}T12:00:00Z`));
    const body = r.status === 200 ? await r.json() : {};
    ok('day: today is served', r.status === 200 && body.day === d0 && body.rounds.length === 5, r.status);
    ok('day: rounds carry items with returns', body.rounds?.every(x => x.items.length && typeof x.items[0][3] === 'number'));
    ok('day: short cache for a recent day', r.headers.get('cache-control') === 'public, max-age=300', r.headers.get('cache-control'));
    // At 09:59 UTC it's already tomorrow in UTC+14 (10:00 is midnight there); at 10:00 the day after starts.
    ok('day: tomorrow is served once it has started in UTC+14', (await get(`/api/day/${next}`, at(`${d0}T10:00:00Z`))).status === 200);
    ok('day: tomorrow is refused before it starts anywhere', (await get(`/api/day/${next}`, at(`${d0}T09:59:59Z`))).status === 404);
    r = await get(`/api/day/${later}`, at(`${d0}T23:00:00Z`));
    ok('day: a future day is refused, saying not yet', r.status === 404 && (await r.json()).error === 'not yet');
    ok('day: an old day gets a long cache', (await get(`/api/day/${days[0]}`, at(`${d0}T12:00:00Z`))).headers.get('cache-control') === 'public, max-age=86400');
    for (const bad of ['2026-13-01', '2026-02-30', '26-12-21', '2026-12-21x', '..%2f..%2fprices', '2020-01-01'])
      ok(`day: rejects ${bad}`, (await get(`/api/day/${bad}`, at(`${d0}T12:00:00Z`))).status === 404);
    ok('day: POST refused', (await puzzle.handle(new Request(`https://stockpilegame.app/api/day/${d0}`, { method: 'POST' }), env)).status === 405);
    ok('day: no bucket, 404 not a crash', (await puzzle.handle(new Request(`https://stockpilegame.app/api/day/${d0}`), {})).status === 404);

    const periods = readdirSync(new URL('vault/', keysDir));
    const seeds = new Set();
    let vgood = true, vmsg = '';
    for (const per of periods) {
      const idx = JSON.parse(readFileSync(new URL(`vault/${per}/index.json`, keysDir), 'utf8'));
      const grp = Object.fromEntries(idx.cats);
      for (let i = 0; i < 20; i++) {
        const res = await get(`/api/vault/${per}`);
        const v = await res.json();
        seeds.add(v.seed);
        const ids = v.rounds.map(x => x.id), groups = ids.map(id => grp[id]).filter(Boolean);
        if (res.status !== 200 || v.period.id !== per || new Set(ids).size !== 5 || groups.length !== new Set(groups).size || v.rounds.some(x => x.items.length < 8)
          || res.headers.get('cache-control') !== 'no-store') { vgood = false; vmsg = `${per} ${JSON.stringify(ids)}`; }
      }
    }
    ok(`vault: 5 distinct categories, one per group, 8+ answers, no-store (${periods.length} periods x 20)`, vgood, vmsg);
    ok('vault: a fresh seed each time', seeds.size > periods.length * 15, seeds.size);
    ok('vault: same seed deals the same categories', JSON.stringify(puzzle.deal([['a', ''], ['b', 'x'], ['c', 'x'], ['d', ''], ['e', ''], ['f', '']], 42)) === JSON.stringify(puzzle.deal([['a', ''], ['b', 'x'], ['c', 'x'], ['d', ''], ['e', ''], ['f', '']], 42)));
    ok('vault: unknown period 404', (await get('/api/vault/1999')).status === 404);
    ok('vault: bad period 404', (await get('/api/vault/..%2f')).status === 404);
    ok('router: /api/day goes to puzzle', (await worker.fetch(new Request(`https://stockpilegame.app/api/day/2099-01-01`), env, {})).status === 404);
  }
}

for (const [k, s] of Object.entries(samples)) {
  const t = performance.now(), b = await card(parse(s)), ms = performance.now() - t;
  console.log(`     ${k}: ${b.length} bytes in ${ms.toFixed(1)} ms`);
  if (out) writeFileSync(`${out}/card_${k}.png`, b);
}
console.log(fails ? `${fails} FAILED` : 'all passed');
process.exit(fails ? 1 : 0);
