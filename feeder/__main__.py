"""python -m feeder          build site/data/latest.json
python -m feeder --check  only test that every feed works"""
import json
import pathlib
import sys
import time

import yaml

from .collect import collect, select
from .summarize import summarize

ROOT = pathlib.Path(__file__).resolve().parent.parent
SEEN = ROOT / "state" / "seen.json"
OUT = ROOT / "site" / "data" / "latest.json"


def main():
    config = yaml.safe_load((ROOT / "feeds.yaml").read_text("utf-8"))
    now = int(time.time())
    found, status = collect(config["sources"])
    for s in status:
        newest = max((i["time"] or 0 for i in found[s["name"]]), default=0)
        age = f"newest {(now - newest) / 86400:.1f} days ago" if newest else ""
        print(f"{'FAIL' if s['error'] else 'ok':4} {s['name']:32} {s['found']:3} {s['error'] or age}")
    if "--check" in sys.argv:
        return int(any(s["error"] for s in status))
    if not any(found.values()):
        print("Every feed failed: keeping yesterday's page", file=sys.stderr)
        return 1

    seen = json.loads(SEEN.read_text()) if SEEN.exists() else {}
    # A second run on the same day rebuilds the page instead of emptying it.
    earlier = {k for k, t in seen.items() if now - t > 12 * 3600}
    items = select(config, found, earlier, now)
    digest, used_ai = summarize(items, config["model"])
    for i in items:
        del i["text"]
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps({
        "generated": now, "ai": used_ai, "digest": digest,
        "sections": [{"id": s["id"], "title": s["title"]} for s in config["sections"]],
        "items": items, "failed": [s["name"] for s in status if s["error"]],
    }, ensure_ascii=False, indent=1), "utf-8")

    for i in items:
        seen.setdefault(i["id"], now)
    SEEN.parent.mkdir(exist_ok=True)
    SEEN.write_text(json.dumps({k: t for k, t in seen.items() if now - t < 60 * 86400}, indent=0))
    print(f"{len(items)} items written")
    return 0


sys.exit(main())
