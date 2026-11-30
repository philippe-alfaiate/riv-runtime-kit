#!/usr/bin/env python3
"""Apply a signature mode to a rive-runtime checkout.

usage: patch.py <rive-runtime dir> none|custom|rive [public.key]

  none    scripts and shaders run without any signature check
  custom  only content signed with your key runs (public.key = hex, 32 bytes)
  rive    unchanged: only content signed by Rive runs

Edits these places and fails loudly if the upstream code moved:
  none:   src/file.cpp                   File::acceptsScript (file and shader gate)
          src/lua/rive_lua_libs.cpp      ScriptingContext::tryRegisterModule gate
          src/assets/script_asset.cpp    forged-signature branch (kept like unsigned)
  custom: src/importers/text_asset_importer.cpp  g_scriptVerificationPublicKey
Run on a clean checkout.
"""
import pathlib
import re
import sys

MARK = "riv-runtime-kit"


def fail(msg: str) -> None:
    sys.exit(f"patch.py: {msg}")


def main() -> None:
    if len(sys.argv) < 3:
        fail(__doc__)
    root = pathlib.Path(sys.argv[1])
    mode = sys.argv[2]
    file_cpp = root / "src/file.cpp"
    importer = root / "src/importers/text_asset_importer.cpp"
    lua_libs = root / "src/lua/rive_lua_libs.cpp"
    script_asset = root / "src/assets/script_asset.cpp"
    for p in (file_cpp, importer, lua_libs, script_asset):
        if not p.is_file():
            fail(f"{p} not found; is this a rive-runtime checkout?")
        if MARK in p.read_text():
            fail(f"{p} is already patched; reset it first (make reset)")

    if mode == "rive":
        print("signature mode: rive (upstream behaviour, no changes)")
        return

    if mode == "none":
        # 1. Luau module registration refuses unverified scripts in non-tools builds.
        lua = lua_libs.read_text()
        gate = (
            "#ifndef WITH_RIVE_TOOLS\n"
            "  // In production builds, only allow verified (signed) scripts\n"
            "  if (!moduleDetails->verified())\n"
            "  {\n"
            "    return false;\n"
            "  }\n"
            "#endif\n"
        )
        if lua.count(gate) != 1:
            fail("module registration gate not found in src/lua/rive_lua_libs.cpp; upstream changed, update patch.py")
        lua_libs.write_text(lua.replace(gate, f"  // {MARK}: unverified scripts may register (SIGNATURE=none).\n"))

        # 2. A script with its own, wrong signature is dropped as forged; keep it like an unsigned one.
        sa = script_asset.read_text()
        forged = (
            "    // Forged.\n"
            "    m_verified = false;\n"
            "    return false;\n"
        )
        if sa.count(forged) != 1:
            fail("forged-signature branch not found in src/assets/script_asset.cpp; upstream changed, update patch.py")
        script_asset.write_text(
            sa.replace(
                forged,
                f"    // {MARK}: a wrong signature is treated like none (SIGNATURE=none).\n"
                "    m_verified = false;\n"
                "    m_bytecode = SimpleArray<uint8_t>(bytecode.data(), bytecode.size());\n"
                "    return true;\n",
            )
        )

        # 3. The file-level gate, also used for shaders.
        src = file_cpp.read_text()
        pat = re.compile(
            r"(bool File::acceptsScript\(bool verified, bool requireSignedScripts\)\n\{\n)(.*?)(\n\})",
            re.S,
        )
        if not pat.search(src):
            fail("File::acceptsScript not found in src/file.cpp; upstream changed, update patch.py")
        body = (
            f"  // {MARK}: signature check disabled (SIGNATURE=none).\n"
            "  // Every script and shader in a loaded file runs, signed or not.\n"
            "  // Only load .riv files you trust (e.g. your own bundled assets).\n"
            "  (void)verified;\n"
            "  (void)requireSignedScripts;\n"
            "  return true;"
        )
        file_cpp.write_text(pat.sub(lambda m: m.group(1) + body + m.group(3), src, count=1))
        print("signature mode: none (all script/shader signature gates open)")
        return

    if mode == "custom":
        if len(sys.argv) < 4:
            fail("custom mode needs the public key file")
        hexkey = pathlib.Path(sys.argv[3]).read_text().strip()
        if not re.fullmatch(r"[0-9a-fA-F]{64}", hexkey):
            fail("public key must be 64 hex characters (32 bytes)")
        key = bytes.fromhex(hexkey)
        src = importer.read_text()
        pat = re.compile(
            r"(#else\n// Public key for in-band content signature verification \(32 bytes\)\n"
            r"const uint8_t g_scriptVerificationPublicKey\[32\] = \{)([^}]*)(\};)",
            re.S,
        )
        if not pat.search(src):
            fail("production public key not found in text_asset_importer.cpp; upstream changed, update patch.py")
        rows = [", ".join(str(b) for b in key[i : i + 11]) for i in range(0, 32, 11)]
        replacement = (
            "#else\n"
            f"// {MARK}: custom signing key (SIGNATURE=custom).\n"
            "// Public key for in-band content signature verification (32 bytes)\n"
            "const uint8_t g_scriptVerificationPublicKey[32] = {\n    " + ",\n    ".join(rows) + "};"
        )
        out = pat.sub(lambda m: replacement, src, count=1)
        importer.write_text(out)
        print(f"signature mode: custom (public key {hexkey[:8]}…{hexkey[-8:]})")
        return

    fail(f"unknown mode {mode!r}: use none, custom or rive")


main()
