#!/usr/bin/env python3
"""Rename the built package and record how it was built.

usage: package.py <dist dir> <package name> <mode> <rive-wasm ref> <rive-runtime ref> [public.key]
"""
import json
import pathlib
import sys

dist = pathlib.Path(sys.argv[1])
name, mode, wasm_ref, runtime_ref = sys.argv[2:6]
pub = pathlib.Path(sys.argv[6]).read_text().strip() if len(sys.argv) > 6 else None

pkg_path = dist / "package.json"
pkg = json.loads(pkg_path.read_text())
upstream = f"{pkg['name']}@{pkg['version']}"
pkg["name"] = name
pkg["description"] = (
    f"Rive web runtime ({upstream}) rebuilt by riv-runtime-kit with script/shader signature mode '{mode}'. "
    "Not an official Rive package."
)
pkg["private"] = True
pkg.setdefault("files", [])
for extra in ("FORK.md", "fork.json"):
    if extra not in pkg["files"]:
        pkg["files"].append(extra)
pkg_path.write_text(json.dumps(pkg, indent=2) + "\n")

info = {
    "upstream": upstream,
    "rive-wasm": wasm_ref,
    "rive-runtime": runtime_ref,
    "signature": mode,
    "publicKey": pub,
}
(dist / "fork.json").write_text(json.dumps(info, indent=2) + "\n")

policy = {
    "none": "Scripts and shaders run without any signature check. Load only .riv files you trust.",
    "custom": f"Only scripts and shaders signed with the key below run.\n\nPublic key: `{pub}`",
    "rive": "Unchanged upstream policy: only Rive-signed scripts and shaders run.",
}[mode]
(dist / "FORK.md").write_text(
    f"""# {name}

Built from Rive's MIT-licensed runtime ({upstream}; rive-wasm `{wasm_ref[:12]}`,
rive-runtime `{runtime_ref[:12]}`) by riv-runtime-kit. Not an official Rive build; not affiliated with or endorsed by Rive.

Signature mode: **{mode}**. {policy}

Everything else is upstream code, under its MIT license (see LICENSE in the
upstream repositories).
"""
)
print(f"packaged {name} ({upstream}, signature={mode})")
