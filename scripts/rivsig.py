#!/usr/bin/env python3
"""Inspect and replace the embedded script/shader signature of a .riv file.

usage:
  rivsig.py <schema.json> info    <in.riv>
  rivsig.py <schema.json> payload <in.riv> <out.bin>          bytes the signature covers
  rivsig.py <schema.json> setsig  <in.riv> <sig> <out.riv>    write a new 64-byte signature
  rivsig.py <schema.json> tamper  <in.riv> <out.riv>          flip a signature byte (for tests)

The runtime verifies embedded scripts and shaders together: one signature over
the concatenation of every embedded payload (each without its 1-byte flags and
optional 64-byte signature header), in file order. The signature is stored in a
FileAssetContents "signature" property. Re-signing replaces those 64 bytes in
place, so nothing else in the file moves.
"""
import json
import struct
import sys

SIG_KEY = "FileAssetContents.signature"
BYTES_KEY = "FileAssetContents.bytes"


def parse(b, field):
    if b[:4] != b"RIVE":
        sys.exit("rivsig.py: not a .riv file")
    i = 4

    def vu():
        nonlocal i
        r = sh = 0
        while True:
            c = b[i]
            i += 1
            r |= (c & 127) << sh
            sh += 7
            if not c & 128:
                return r

    vu(), vu(), vu()  # major, minor, file id
    keys = []
    while (k := vu()) != 0:
        keys.append(k)
    toc, cur, bit = {}, 0, 8
    for k in keys:  # 2-bit field types, four per uint32
        if bit == 8:
            cur = struct.unpack_from("<I", b, i)[0]
            i += 4
            bit = 0
        toc[k] = ["Uint", "String", "Double", "Color"][(cur >> bit) & 3]
        bit += 2
    objs = []
    while i < len(b):
        t = vu()
        props = []
        while (k := vu()) != 0:
            ft = field.get(k) or toc.get(k)
            if ft in ("Uint", "Id", "FractionalIndex"):
                vu()
            elif ft == "Bool":
                i += 1
            elif ft in ("Double", "Color"):
                i += 4
            elif ft in ("String", "Bytes"):
                n = vu()
                props.append((k, i, n))
                i += n
            else:
                sys.exit(f"rivsig.py: unknown field type for property {k}; regenerate the schema for this runtime")
        objs.append((t, props))
    return objs


def main() -> None:
    if len(sys.argv) < 4:
        sys.exit(__doc__)
    schema = json.load(open(sys.argv[1]))
    field = {int(k): v for k, v in schema["field"].items()}
    types = {int(k): v for k, v in schema["types"].items()}
    names = {v: int(k) for k, v in schema["props"].items()}
    sig_key, bytes_key = names[SIG_KEY], names[BYTES_KEY]
    cmd, path = sys.argv[2], sys.argv[3]
    b = bytearray(open(path, "rb").read())

    payload, sigs, count, last = bytearray(), [], 0, None
    for t, props in parse(b, field):
        name = types.get(t, str(t))
        if name == "FileAssetContents" and last in ("ScriptAsset", "ShaderAsset"):
            for k, off, n in props:
                if k == bytes_key and n:
                    hdr = 1 + (64 if b[off] & 0x80 else 0)
                    payload += b[off + hdr : off + n]
                    count += 1
                elif k == sig_key:
                    sigs.append((off, n))
        if name != "FileAssetContents":
            last = name

    if cmd == "info":
        print(f"embedded scripts/shaders: {count} ({len(payload)} bytes); signatures: {len(sigs)}")
        return
    if count == 0:
        sys.exit("rivsig.py: no embedded scripts or shaders in this file")
    if len(sigs) != 1:
        sys.exit(f"rivsig.py: expected one signature, found {len(sigs)}; this tool handles the single-signature case")
    off, n = sigs[0]
    if cmd == "payload":
        open(sys.argv[4], "wb").write(payload)
    elif cmd == "setsig":
        new = open(sys.argv[4], "rb").read()
        if len(new) != n:
            sys.exit(f"rivsig.py: signature is {len(new)} bytes, the file has room for {n}")
        b[off : off + n] = new
        open(sys.argv[5], "wb").write(b)
    elif cmd == "tamper":
        b[off] ^= 0xFF
        open(sys.argv[4], "wb").write(b)
    else:
        sys.exit(__doc__)


main()
