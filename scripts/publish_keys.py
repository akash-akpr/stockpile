"""Upload dist/keys/ (scripts/build_keys.py) to the private R2 bucket under keys/, where the
Worker serves it (worker/src/puzzle.js). The daily workflow (daily-publish.yml) runs it after
every check passes; that's the data going live, with no human step (the user's rule, 2026-12-20).

Rules:
  - A day that has started anywhere (the Worker serves a date once it has begun in UTC+14),
    or starts within the next hour, is never overwritten once uploaded: players mid-game keep
    the answers they started with. It's uploaded only if it's missing. So a run at 06:30 UTC
    can still refresh tomorrow, which no one can play until 10:00 UTC.
  - Later days and the Vault files are uploaded when their content changed (MD5 against the
    object's etag), so a run that changes nothing uploads nothing.
  - Nothing is deleted.
  - --only-new uploads only files R2 doesn't have yet and changes nothing that exists. The
    deploy (pages.yml) uses it before publishing a page, so a period the page newly names
    (a January Vault year) is already there, without overwriting the daily run's fresher data.
  - --hold-vault leaves every Vault file alone and uploads only days (data_guard.py --daily asks
    for it when an old return looks wrong): the Vault keeps what's already up.

Needs CLOUDFLARE_API_TOKEN (R2 edit) and CLOUDFLARE_ACCOUNT_ID, as in CI.
  python3 scripts/publish_keys.py [--dry-run] [--now YYYY-MM-DDTHH:MM]   (--now in UTC, for tests)
Uses Cloudflare's REST API with urllib (no packages).
"""
import argparse, concurrent.futures, datetime, hashlib, json, os, pathlib, sys, time, urllib.parse, urllib.request

ROOT = pathlib.Path(__file__).resolve().parent.parent
SRC = ROOT / "dist/keys"
BUCKET = "stockpile-data"
API = "https://api.cloudflare.com/client/v4/accounts/{acct}/r2/buckets/{bucket}/objects"


def call(method, url, token, body=None, ctype=None, tries=3):
    """One API request, retried with backoff on a timeout or a 5xx/429 (an upload is idempotent)."""
    for n in range(tries):
        req = urllib.request.Request(url, data=body, method=method, headers={"Authorization": f"Bearer {token}"})
        if ctype:
            req.add_header("Content-Type", ctype)
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                return r.read()
        except (TimeoutError, OSError) as e:
            code = getattr(e, "code", None)
            if n == tries - 1 or (code is not None and code < 500 and code != 429):
                raise
            time.sleep(2 * (n + 1))


def existing(base, token):
    """{key: etag} for every object under keys/."""
    out, cursor = {}, None
    while True:
        q = {"prefix": "keys/", "per_page": "1000", **({"cursor": cursor} if cursor else {})}
        d = json.loads(call("GET", base + "?" + urllib.parse.urlencode(q), token))
        if not d.get("success"):
            sys.exit(f"listing R2 failed: {d.get('errors')}")
        for o in d.get("result") or []:
            out[o["key"]] = o.get("etag", "").strip('"')
        info = d.get("result_info") or {}
        cursor = info.get("cursor")
        if not (info.get("is_truncated") and cursor):
            return out


LEAD = datetime.timedelta(hours=14)  # the earliest time zone, UTC+14 (as in worker/src/puzzle.js latestDay)
MARGIN = datetime.timedelta(hours=1)  # an upload must finish within this; don't shrink it to 0


def frozen_until(now):
    """The last date that has started anywhere by now + MARGIN. now: a naive UTC datetime."""
    return (now + LEAD + MARGIN).date().isoformat()


def plan(files, have, now, only_new=False):
    """[(key, path, why)] to upload. files: {key: path}; have: {key: etag}; now: naive UTC datetime."""
    frozen = frozen_until(now)
    todo = []
    for key, path in sorted(files.items()):
        if key not in have:
            todo.append((key, path, "new"))
            continue
        if only_new:
            continue
        if key.startswith("keys/days/") and key[len("keys/days/"):][:10] <= frozen:
            continue  # started (or about to): never changed once it's up
        if hashlib.md5(path.read_bytes()).hexdigest() != have[key]:
            todo.append((key, path, "changed"))
    return todo


def main():
    ap = argparse.ArgumentParser(description="Upload dist/keys/ to R2")
    ap.add_argument("--dry-run", action="store_true", help="list what would upload, change nothing")
    ap.add_argument("--only-new", action="store_true", help="upload only files not in R2 yet; change nothing that exists")
    ap.add_argument("--hold-vault", action="store_true", help="upload day files only; leave the Vault as it is")
    ap.add_argument("--now", type=datetime.datetime.fromisoformat,
                    default=datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None, microsecond=0))
    a = ap.parse_args()
    token, acct = os.environ.get("CLOUDFLARE_API_TOKEN"), os.environ.get("CLOUDFLARE_ACCOUNT_ID")
    if not token or not acct:
        sys.exit("needs CLOUDFLARE_API_TOKEN and CLOUDFLARE_ACCOUNT_ID")
    if not SRC.exists():
        sys.exit("no dist/keys; run python3 scripts/build_keys.py first")
    files = {"keys/" + p.relative_to(SRC).as_posix(): p for p in SRC.rglob("*.json")}
    if a.hold_vault:
        files = {k: p for k, p in files.items() if not k.startswith("keys/vault/")}
        print("Vault held back: only day files are considered")
    base = API.format(acct=acct, bucket=BUCKET)
    have = existing(base, token)
    todo = plan(files, have, a.now, a.only_new)
    print(f"days up to {frozen_until(a.now)} have started somewhere: those already up stay as they are")
    if a.dry_run:
        for key, _, why in todo:
            print(f"would upload {key} ({why})")
    else:
        def put(t):
            d = json.loads(call("PUT", f"{base}/{urllib.parse.quote(t[0])}", token, t[1].read_bytes(), "application/json"))
            return None if d.get("success") else f"upload of {t[0]} failed: {d.get('errors')}"
        with concurrent.futures.ThreadPoolExecutor(8) as ex:
            errs = [e for e in ex.map(put, todo) if e]
        if errs:
            sys.exit("\n".join(errs[:10]))
    verb = "would upload" if a.dry_run else "uploaded"
    print(f"{verb} {len(todo)} of {len(files)} files ({sum(1 for t in todo if t[2] == 'new')} new); "
          f"{len(files) - len(todo)} unchanged or frozen")


if __name__ == "__main__":
    main()
