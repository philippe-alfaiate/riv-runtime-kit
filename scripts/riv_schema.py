#!/usr/bin/env python3
"""Extract the .riv property schema from a rive-runtime checkout.

usage: riv_schema.py <rive-runtime dir> <out.json>

Reads include/rive/generated/**_base.hpp (type keys, property keys) and
core_registry.hpp (field type of each property). The result lets rivsig.py walk
any .riv file written for that runtime version.
"""
import json
import pathlib
import re
import sys


def main() -> None:
    root, out = pathlib.Path(sys.argv[1]), sys.argv[2]
    gen = root / "include/rive/generated"
    if not gen.is_dir():
        sys.exit(f"riv_schema.py: {gen} not found; is this a rive-runtime checkout?")
    types, props, keyname = {}, {}, {}
    for f in gen.rglob("*_base.hpp"):
        s = f.read_text()
        cm = re.search(r"class (\w+)Base\b", s)
        if not cm:
            continue
        cls = cm.group(1)
        tm = re.search(r"typeKey = (\d+);", s)
        if tm:
            types[int(tm.group(1))] = cls
        for pm in re.finditer(r"(\w+)PropertyKey = (\d+);", s):
            keyname[f"{cls}Base::{pm.group(1)}"] = int(pm.group(2))
            props.setdefault(int(pm.group(2)), f"{cls}.{pm.group(1)}")
    reg = (gen / "core_registry.hpp").read_text()
    body = reg[reg.index("static int propertyFieldId") :]
    field, pending = {}, []
    for line in body.splitlines():
        m = re.match(r"\s*case (\w+Base::\w+)PropertyKey:", line)
        if m:
            pending.append(m.group(1))
            continue
        m = re.match(r"\s*return Core(\w+)Type::id;", line)
        if m:
            for p in pending:
                if p in keyname:
                    field[keyname[p]] = m.group(1)
            pending = []
        if re.match(r"\s*default:", line):
            break
    json.dump({"types": types, "props": props, "field": field}, open(out, "w"))
    print(f"schema: {len(types)} types, {len(field)} typed properties -> {out}")


main()
