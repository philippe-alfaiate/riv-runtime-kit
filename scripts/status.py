#!/usr/bin/env python3
"""Record which upstream versions the kit builds, and write the README badges.

usage:
  status.py tested <version>                  exit 0 if that version was already checked
  status.py record <version> pass|fail <latest>

Files (in .github/status/, read by shields.io through raw.githubusercontent.com):
  status.json           history of checked versions
  badge-working.json    "works with Rive <last version that passed>"
  badge-latest.json     "latest Rive <version>: supported / not yet"
"""
import datetime
import json
import pathlib
import sys

DIR = pathlib.Path(__file__).resolve().parent.parent / ".github/status"
STATUS = DIR / "status.json"


def load() -> dict:
    if STATUS.is_file():
        return json.loads(STATUS.read_text())
    return {"lastWorking": None, "latest": None, "latestSupported": False, "checked": None, "results": {}}


def save(st: dict) -> None:
    DIR.mkdir(parents=True, exist_ok=True)
    STATUS.write_text(json.dumps(st, indent=2) + "\n")
    working = st["lastWorking"]
    (DIR / "badge-working.json").write_text(
        json.dumps(
            {
                "schemaVersion": 1,
                "label": "works with Rive",
                "message": working or "none yet",
                "color": "brightgreen" if working else "lightgrey",
            }
        )
        + "\n"
    )
    latest, ok = st["latest"], st["latestSupported"]
    (DIR / "badge-latest.json").write_text(
        json.dumps(
            {
                "schemaVersion": 1,
                "label": f"latest Rive {latest}" if latest else "latest Rive",
                "message": "supported" if ok else "not yet supported",
                "color": "brightgreen" if ok else "red",
            }
        )
        + "\n"
    )


def vkey(v: str):
    return tuple(int(x) for x in v.split("."))


def main() -> None:
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    st = load()
    if cmd == "tested" and len(sys.argv) == 3:
        sys.exit(0 if sys.argv[2] in st["results"] else 1)
    if cmd == "record" and len(sys.argv) == 5:
        version, result, latest = sys.argv[2], sys.argv[3], sys.argv[4]
        if result not in ("pass", "fail"):
            sys.exit("status.py: result must be pass or fail")
        st["results"][version] = result
        passed = [v for v, r in st["results"].items() if r == "pass"]
        st["lastWorking"] = max(passed, key=vkey) if passed else None
        st["latest"] = latest
        st["latestSupported"] = st["results"].get(latest) == "pass"
        st["checked"] = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        save(st)
        print(f"recorded {version}: {result}; works with {st['lastWorking']}; latest {latest} supported={st['latestSupported']}")
        return
    sys.exit(__doc__)


main()
