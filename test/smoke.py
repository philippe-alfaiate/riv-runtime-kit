#!/usr/bin/env python3
"""Smoke-test a built runtime in headless Chrome.

usage: smoke.py <dist dir> <none|custom|rive> <scripted .riv> <schema.json> [rivsign secret.key]

Uses a .riv whose embedded scripts draw a red shape (script_path_effects_test.riv from
the runtime's own test assets, Rive-signed). It makes a tampered copy and, when a
secret key is given, a copy re-signed with that key, loads each one, and counts the
red pixels the scripts draw. Expected:

  mode     original  tampered  re-signed (your key)
  none     runs      runs      runs
  custom   blocked   blocked   runs
  rive     runs      blocked   blocked
"""
import functools
import http.server
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile
import threading

HERE = pathlib.Path(__file__).resolve().parent
KIT = HERE.parent
EXPECT = {
    "none": {"original": True, "tampered": True, "resigned": True},
    "custom": {"original": False, "tampered": False, "resigned": True},
    "rive": {"original": True, "tampered": False, "resigned": False},
}


def chrome_binary() -> str:
    for name in (os.environ.get("CHROME"), "google-chrome-stable", "google-chrome", "chromium", "chromium-browser"):
        if name and shutil.which(name):
            return shutil.which(name)
    sys.exit("smoke.py: no Chrome/Chromium found (set CHROME=/path/to/chrome)")


def main() -> None:
    if len(sys.argv) < 5:
        sys.exit(__doc__)
    dist, mode, asset, schema = pathlib.Path(sys.argv[1]), sys.argv[2], pathlib.Path(sys.argv[3]), sys.argv[4]
    signer = sys.argv[5:7] if len(sys.argv) >= 7 else None  # [rivsign, secret.key]
    if mode not in EXPECT:
        sys.exit(f"smoke.py: unknown mode {mode}")
    if not (dist / "rive.js").is_file():
        sys.exit(f"smoke.py: {dist} has no rive.js")
    if not asset.is_file():
        sys.exit(f"smoke.py: test asset {asset} not found")

    work = pathlib.Path(tempfile.mkdtemp(prefix="riv-smoke-"))
    try:
        shutil.copytree(dist, work / "rt")
        shutil.copy(HERE / "smoke.html", work / "smoke.html")
        shutil.copy(asset, work / "original.riv")
        rivsig = [sys.executable, "-I", str(KIT / "scripts/rivsig.py"), schema]
        subprocess.run(rivsig + ["tamper", work / "original.riv", work / "tampered.riv"], check=True)
        cases = ["original", "tampered"]
        if signer:
            rivsign, secret = signer
            subprocess.run(rivsig + ["payload", work / "original.riv", work / "payload.bin"], check=True)
            subprocess.run([rivsign, "sign", secret, work / "payload.bin", work / "payload.sig"], check=True)
            subprocess.run(rivsig + ["setsig", work / "original.riv", work / "payload.sig", work / "resigned.riv"], check=True)
            cases.append("resigned")

        class Quiet(http.server.SimpleHTTPRequestHandler):
            def log_message(self, *args):
                pass

        handler = functools.partial(Quiet, directory=str(work))
        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        port = server.server_address[1]

        chrome = chrome_binary()
        failures = 0
        for case in cases:
            url = f"http://127.0.0.1:{port}/smoke.html?rt=rt&f={case}.riv"
            res = subprocess.run(
                [chrome, "--headless=new", "--disable-gpu", "--no-first-run", "--no-sandbox",
                 f"--user-data-dir={work / 'chrome'}", "--virtual-time-budget=20000", "--dump-dom", url],
                capture_output=True, text=True, timeout=120,
            )
            m = re.search(r"RESULT red=(\d+)", res.stdout)
            if not m:
                err = re.search(r"RESULT (error=[^<]*)", res.stdout)
                print(f"  {case:9} ERROR {err.group(1) if err else 'no result'}")
                failures += 1
                continue
            red = int(m.group(1))
            runs = red > 1000
            want = EXPECT[mode][case]
            ok = runs == want
            failures += not ok
            print(f"  {case:9} scripts {'run    ' if runs else 'blocked'} (red={red:6})  expected {'run' if want else 'blocked':7}  {'ok' if ok else 'FAIL'}")
        server.shutdown()
        if failures:
            sys.exit(f"smoke test FAILED for SIGNATURE={mode}")
        print(f"smoke test passed for SIGNATURE={mode}")
    finally:
        shutil.rmtree(work, ignore_errors=True)


main()
