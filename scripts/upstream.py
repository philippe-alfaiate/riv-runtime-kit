#!/usr/bin/env python3
"""Find and resolve upstream Rive web runtime versions.

usage:
  upstream.py latest                 latest @rive-app/canvas version on npm
  upstream.py current                RIVE_VERSION in upstream.env
  upstream.py resolve <version>      print upstream.env lines for that version

resolve maps a version to the rive-wasm release tag of the same name, the
rive-runtime commit its wasm/submodules/rive-runtime submodule points to, and
the Emscripten version its wasm/get_emcc.sh asks for. Set GITHUB_TOKEN to avoid
the anonymous GitHub API rate limit.
"""
import base64
import json
import os
import pathlib
import re
import sys
import urllib.request

WASM_REPO = "rive-app/rive-wasm"
NPM_PACKAGE = "@rive-app/canvas"
ENV_FILE = pathlib.Path(__file__).resolve().parent.parent / "upstream.env"


def get(url: str, github: bool = True):
    req = urllib.request.Request(url, headers={"User-Agent": "riv-runtime-kit", "Accept": "application/json"})
    token = os.environ.get("GITHUB_TOKEN")
    if github and token:
        req.add_header("Authorization", f"Bearer {token}")
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def gh(path: str):
    return get(f"https://api.github.com/repos/{WASM_REPO}/{path}")


def latest() -> str:
    return get(f"https://registry.npmjs.org/{NPM_PACKAGE.replace('/', '%2F')}/latest", github=False)["version"]


def current() -> str:
    m = re.search(r"^RIVE_VERSION\s*=\s*(\S+)", ENV_FILE.read_text(), re.M)
    if not m:
        sys.exit("upstream.py: no RIVE_VERSION in upstream.env")
    return m.group(1)


def resolve(version: str) -> str:
    if not re.fullmatch(r"\d+\.\d+\.\d+", version):
        sys.exit(f"upstream.py: {version!r} is not a version like 2.55.1")
    ref = gh(f"git/ref/tags/{version}")["object"]
    while ref["type"] == "tag":  # annotated tag -> the commit it points to
        ref = gh(f"git/tags/{ref['sha']}")["object"]
    wasm = ref["sha"]
    sub = gh(f"contents/wasm/submodules/rive-runtime?ref={wasm}")
    if sub.get("type") != "submodule":
        sys.exit("upstream.py: wasm/submodules/rive-runtime is not a submodule at that tag")
    runtime = sub["sha"]
    emcc = base64.b64decode(gh(f"contents/wasm/get_emcc.sh?ref={wasm}")["content"]).decode()
    m = re.search(r'EMSDK_VERSION="\$\{RIVE_WASM_EMSDK_VERSION:-([0-9.]+)\}"', emcc) or re.search(
        r"emsdk install ([0-9.]+)", emcc
    )
    if not m:
        sys.exit("upstream.py: could not find the Emscripten version in wasm/get_emcc.sh")
    return (
        "# Upstream version the kit builds. Updated by .github/workflows/upstream.yml\n"
        "# (scripts/upstream.py resolve <version>); command-line variables override these.\n"
        f"RIVE_VERSION = {version}\n"
        f"RIVE_WASM_REF = {wasm}\n"
        f"RIVE_RUNTIME_REF = {runtime}\n"
        f"EMSDK_VERSION = {m.group(1)}\n"
    )


def main() -> None:
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "latest":
        print(latest())
    elif cmd == "current":
        print(current())
    elif cmd == "resolve" and len(sys.argv) == 3:
        sys.stdout.write(resolve(sys.argv[2]))
    else:
        sys.exit(__doc__)


main()
