// Unsubscribe link for the maintainer's weekly usage email (scripts/analytics/weekly_email.py).
//
//   GET  /api/report/unsubscribe?k=<key>  a page with one button. It changes nothing, because
//                                         mail scanners open links on their own.
//   POST /api/report/unsubscribe?k=<key>  turns the email off (the button, or the mail app's own
//                                         Unsubscribe, RFC 8058).
//
// The key is a random string the script keeps in R2 at report/key. Off means the object
// report/unsubscribed exists; the script looks for it before every send. No address is stored.

const page = (status, title, body) => new Response(
  `<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width"><meta name="robots" content="noindex"><title>${title}</title>`
  + '<style>body{font:17px/1.5 system-ui,sans-serif;max-width:30em;margin:15vh auto;padding:0 1em}button{font:inherit;padding:.6em 1.2em}</style>'
  + `<h1>${title}</h1>${body}</html>`,
  { status, headers: { 'content-type': 'text/html; charset=utf-8', 'cache-control': 'no-store', 'referrer-policy': 'no-referrer', 'x-content-type-options': 'nosniff' } });

export async function handle(req, env) {
  const url = new URL(req.url);
  if (url.pathname !== '/api/report/unsubscribe') return new Response('Not found', { status: 404 });
  if (!['GET', 'HEAD', 'POST'].includes(req.method)) return new Response(null, { status: 405, headers: { allow: 'GET, HEAD, POST' } });
  const given = url.searchParams.get('k') || '';
  const obj = /^[0-9a-f]{48}$/.test(given) && env.KEYS ? await env.KEYS.get('report/key') : null;
  if (!obj || (await obj.text()).trim() !== given) return page(404, 'Link not recognised', '<p>Use the link in the latest email.</p>');
  if (req.method === 'POST') {
    await env.KEYS.put('report/unsubscribed', new Date().toISOString());
    return page(200, 'You’re unsubscribed', '<p>The weekly Stockpile email is off. To turn it back on, run <code>make weekly-email ARGS=--on</code>.</p>');
  }
  return page(200, 'Stop the weekly email?', '<form method="post"><button>Unsubscribe</button></form>');
}
