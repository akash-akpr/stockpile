"""Fail unless a built public page inlines only the data players may see (no answers).

  python3 scripts/check_public_page.py dist/index.html

Run by checks.yml on every PR and by pages.yml on the exact file it deploys. When
build_page.py's shell() gains a field on purpose, add it to ALLOWED here (and in tests/play.cjs).
"""
import json, pathlib, sys

# periods, name hashes, generic first words, and why each no-stock brand has no stock
ALLOWED = {"gen", "notes", "periods", "pool"}
START = "const DATA="

page = pathlib.Path(sys.argv[1])
# Only the inlined DATA line, so a word in the page's code can't trip it.
lines = [l for l in page.read_text(encoding="utf-8").split("\n") if l.startswith(START)]
if len(lines) != 1:
    sys.exit(f"{page}: expected exactly one line starting {START!r}, found {len(lines)}")
found = set(json.loads(lines[0][len(START):].strip().rstrip(";")))
if found != ALLOWED:
    sys.exit(f"{page}: unexpected fields {sorted(found - ALLOWED)}, missing fields {sorted(ALLOWED - found)}")
print(f"{page}: public data fields OK ({', '.join(sorted(found))})")
