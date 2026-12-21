// Checks the share-link Worker code in Node, with no Cloudflare account needed:
//   node worker/test.mjs [folder]
// Parses good and bad links, checks the preview page, draws sample cards and times them.
// With a folder, the sample cards are saved there as PNGs to look at.
import { writeFileSync } from 'node:fs';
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

for (const [k, s] of Object.entries(samples)) {
  const t = performance.now(), b = await card(parse(s)), ms = performance.now() - t;
  console.log(`     ${k}: ${b.length} bytes in ${ms.toFixed(1)} ms`);
  if (out) writeFileSync(`${out}/card_${k}.png`, b);
}
console.log(fails ? `${fails} FAILED` : 'all passed');
process.exit(fails ? 1 : 0);
