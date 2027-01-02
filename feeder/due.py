"""Decide whether a scheduled run should build. GitHub can start runs hours late, so several are
scheduled. Before 07:00 in Japan each one refreshes the page. Later ones build only if today's
edition is still missing, so the page does not change while it is being read."""
import json
import pathlib
import time

JST = 9 * 3600


def due(generated, now):
    midnight = (now + JST) // 86400 * 86400 - JST
    return now < midnight + 7 * 3600 or generated < midnight + 3600


if __name__ == "__main__":
    f = pathlib.Path(__file__).resolve().parent.parent / "site/data/latest.json"
    generated = json.loads(f.read_text("utf-8"))["generated"] if f.exists() else 0
    print("go=" + str(due(generated, int(time.time()))).lower())
