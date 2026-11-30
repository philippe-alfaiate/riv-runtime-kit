# riv-runtime-kit

[![works with Rive](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/philippe-alfaiate/riv-runtime-kit/main/.github/status/badge-working.json)](https://github.com/philippe-alfaiate/riv-runtime-kit/releases)
[![latest Rive](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/philippe-alfaiate/riv-runtime-kit/main/.github/status/badge-latest.json)](https://github.com/philippe-alfaiate/riv-runtime-kit/actions/workflows/upstream.yml)
[![ci](https://github.com/philippe-alfaiate/riv-runtime-kit/actions/workflows/ci.yml/badge.svg)](https://github.com/philippe-alfaiate/riv-runtime-kit/actions/workflows/ci.yml)

> **Not affiliated with, endorsed by, or supported by Rive.** This is an independent
> project. It contains no Rive code: it downloads Rive's open-source, MIT-licensed
> runtime at build time and builds it. "Rive" is a trademark of its owner, used here
> only to say what the kit builds.

Build your own copy of the Rive web runtime (an equivalent of the `@rive-app/canvas`
npm package) with **your own policy for scripts and shaders** in `.riv` files: no
signature check, your own signing key, or the upstream behaviour.

One `make` command runs everything in a container (Podman or Docker): fetch upstream
at pinned commits, patch a few lines, compile with upstream's own build,
package. Only the result lands on your disk, in `dist/`.

## Why

A `.riv` file can carry **Luau scripts** and **shaders**. The official runtimes run
them only when they are signed with Rive's private key:

- each script or shader is stored as `[flags:1][signature:64 if signed][payload]`;
- the runtime checks the signature with libhydrogen (`hydro_sign_verify`, context
  `"RiveCode"`) against a 32-byte public key compiled into
  `src/importers/text_asset_importer.cpp`;
- unsigned or wrongly signed content is refused at three points: `File::acceptsScript`
  (`src/file.cpp`, also used for shaders), Luau module registration
  (`src/lua/rive_lua_libs.cpp`), and a script carrying a wrong signature of its own is
  dropped as forged (`src/assets/script_asset.cpp`).

So files that were not exported by Rive's editor cannot use scripts or shaders, even
though the runtime itself is MIT-licensed. Everything else in the format (shapes,
images, bones, meshes, state machines, text…) is not gated.

## The three modes

| `SIGNATURE=` | What runs | Use it when |
|---|---|---|
| `none` | every script and shader, signed or not | your app only loads `.riv` files you made |
| `custom` | only content signed with **your** key (`make keygen`) | your app may load files from elsewhere and should accept only yours |
| `rive` | only Rive-signed content (upstream behaviour, nothing patched) | you want a reproducible upstream build |

### Which one?

The signature protects the **people running your app** from code inside `.riv` files
someone else made. It runs on their device; there is no server-side part.

- **Fixed assets you create and ship with your app** (a game, a website): `none` is
  fine. Anyone able to replace a `.riv` file on your server could replace your
  JavaScript too, and that JavaScript can already do anything a script inside a `.riv`
  could.
- **Files from users, partners, downloads or another origin**: use `custom`. Only
  content you signed runs; a tampered or foreign file loads without its scripts.

Upstream never gates wasm script modules (`--scripting_vm=both` builds); the kit does
not change that.

## Prebuilt releases

Each Rive version the kit builds successfully is published on the
[releases page](https://github.com/philippe-alfaiate/riv-runtime-kit/releases) as
`rive-canvas-none-<version>.tgz`: the `SIGNATURE=none` build, smoke-tested in headless
Chrome.

> **`none` builds are for first-party assets only:** they run every script and shader
> in any `.riv` file they load. If your app may load files you did not make, build
> `SIGNATURE=custom` with your own key instead (it can't be prebuilt, since the key is
> yours).

## Version status

The badges above are kept up to date by the
[`upstream` workflow](.github/workflows/upstream.yml), which runs daily:

1. it reads the latest `@rive-app/canvas` version on npm;
2. if that version was not checked yet, it resolves the matching `rive-wasm` release tag,
   its `rive-runtime` submodule commit and its Emscripten version
   (`scripts/upstream.py`);
3. it builds `SIGNATURE=none`, then runs the smoke test: a scripted test file from the
   runtime's own assets must run its scripts, signed by Rive, tampered, and re-signed
   with a throwaway key;
4. on success it pins that version in `upstream.env` and publishes the release; either
   way it records the result in `.github/status/` (`scripts/status.py`).

**works with Rive** is the newest version that passed. **latest Rive** says whether the
newest version on npm is supported yet; when it is red, the kit's patch needs updating
for upstream changes, and the last working version stays usable.

## Requirements

`make`, `git`, a C compiler (only for the signing tool) and `podman` (or `docker` with
`ENGINE=docker`). The build image is `docker.io/library/node:22-trixie`; inside it the
kit installs Emscripten 4.0.23 and premake (cached as an image layer, about 1 GB).

## Quick start

```sh
git clone https://github.com/philippe-alfaiate/riv-runtime-kit
cd riv-runtime-kit

make runtime SIGNATURE=none            # -> dist/rive-canvas-none/

make keygen                            # keys/riv-signing.secret + .public
make runtime SIGNATURE=custom          # -> dist/rive-canvas-custom/

make runtime SIGNATURE=rive            # -> dist/rive-canvas-rive/
```

The first build downloads the toolchain and compiles the whole runtime (count tens of
minutes). The toolchain and the fetched sources are cached as image layers, so later
builds only recompile.

Check a build with `make smoke SIGNATURE=<mode>` (needs Chrome or Chromium; set
`CHROME=` if it is not found).

Settings: `PACKAGE` (`canvas`, `canvas-lite`, `canvas-single`, `webgl2`), `PKG_NAME`,
`KEY_DIR`, `SECRET_KEY`, `PUBLIC_KEY`, `ENGINE`, `ENGINE_OPTS`, `BUILD_OPTS`,
`BASE_IMAGE`, and the upstream pins in `upstream.env` (`RIVE_VERSION`, `RIVE_WASM_REF`,
`RIVE_RUNTIME_REF`, `EMSDK_VERSION`), which you can also override on the command line.

### Rootless Podman without a subuid range

If Podman reports `no subuid ranges found for user` or fails to unpack images with
`lchown ... invalid argument`, give it a separate storage that ignores ownership:

```sh
make runtime SIGNATURE=none ENGINE_OPTS="\
  --root $HOME/.local/share/riv-runtime-kit/storage \
  --runroot $XDG_RUNTIME_DIR/riv-runtime-kit \
  --storage-driver overlay --storage-opt overlay.ignore_chown_errors=true"
```

## Using the result

`dist/<name>/` has the same files as the npm package (`rive.js`, `rive.wasm`, type
definitions; the kit builds only the SIMD wasm, not `rive_fallback.wasm` for browsers
without WebAssembly SIMD), plus `FORK.md` and `fork.json` recording the
mode, the upstream commits and the public key. The package is renamed and marked
private so it cannot be mistaken for the official one.

```js
// copy the folder into your project, or depend on it: "rive-canvas-none": "file:./vendor/rive-canvas-none"
import * as rive from "rive-canvas-none";
import wasmUrl from "rive-canvas-none/rive.wasm?url"; // Vite; or serve the file yourself

rive.RuntimeLoader.setWasmUrl(wasmUrl); // otherwise the official wasm is fetched from a CDN
new rive.Rive({ src: "scene.riv", canvas, stateMachine: "main", autoplay: true });
```

## Signing with your own key

`make keygen` builds `build/rivsign` from the same libhydrogen fork and commit the
runtime links, and writes:

- `keys/riv-signing.secret`: 64-byte secret key (hex, mode 0600). **Keep it private
  and never commit it** (`keys/` is git-ignored). It never enters the container build.
- `keys/riv-signing.public`: 32-byte public key (hex). This one is compiled into the
  runtime.

```sh
make sign   IN=payload.bin OUT=payload.sig    # 64-byte signature, context "RiveCode"
make verify IN=payload.bin SIG=payload.sig    # prints valid / INVALID
make c-array                                  # public key as C bytes
```

What the runtime checks:

- **Scripts and shaders embedded in a file** are verified together: one signature over
  the concatenation of every embedded payload (each without its flags/signature
  header), in file order, carried by the file's signature asset.
- **Scripts or shaders loaded from outside the file** carry their own signature in
  their header, over their own payload.

### Re-signing a .riv file with your key

For `SIGNATURE=custom`, files that already contain scripts (for example exported from
Rive's editor) can be re-signed with your key:

```sh
make riv-info IN=scene.riv                  # embedded scripts/shaders and signatures
make resign   IN=scene.riv OUT=scene.mine.riv
```

`resign` computes the bytes the runtime verifies, signs them with
`keys/riv-signing.secret`, writes the 64-byte signature in place (nothing else in the
file changes) and checks the result with your public key. It handles files with one
embedded signature, which is what an export contains; a file with no signature at all
has no room for one, so the tool that writes the file has to add it. The first run
fetches the pinned runtime's headers to learn the property types (`build/schema.json`).

## How the patch works

`scripts/patch.py` edits a clean upstream checkout:

- `none`: `File::acceptsScript` returns `true`, Luau module registration no longer
  requires a verified script, and a script with a wrong signature of its own is kept like
  an unsigned one.
- `custom`: the production public key in `text_asset_importer.cpp` is replaced with
  yours.
- `rive`: no change.

It matches the exact upstream code and stops with an error if that code has moved,
instead of building something half-patched. Everything else is upstream, unchanged.

## Tested

Built from upstream and loaded in Chrome next to the official package, using a test file from Rive's runtime repository
whose embedded scripts draw path effects. "Runs" means the scripted drawing appears.

| File | official | `SIGNATURE=none` | `SIGNATURE=custom` |
|---|---|---|---|
| Rive-signed original | runs | runs | blocked |
| signature tampered (`rivsig.py tamper`) | blocked | runs | blocked |
| re-signed with your key (`make resign`) | blocked | runs | runs |

`rivsign verify` also accepts Rive's original signature over the payload `rivsig.py`
extracts, with Rive's production public key: the tools compute exactly what the runtime
verifies.

## Updating upstream

The `upstream` workflow does this automatically. By hand:

```sh
python3 scripts/upstream.py latest                   # newest version on npm
python3 scripts/upstream.py resolve 2.56.0 > upstream.env
make runtime SIGNATURE=none && make smoke SIGNATURE=none
```

`resolve` maps the version to the `rive-wasm` release tag of the same name, the commit
its `wasm/submodules/rive-runtime` submodule points to (`.rive_head` in that repo is
not a public commit) and the Emscripten version it asks for. Set `GITHUB_TOKEN` if you
hit GitHub's anonymous rate limit.

## Legal

- **No affiliation.** This project is not affiliated with, endorsed by, or supported
  by Rive. Do not report problems with these builds to Rive.
- **Licenses.** This kit is MIT-licensed (see `LICENSE`). The runtime it builds is
  Rive's MIT-licensed code (`rive-app/rive-runtime`, `rive-app/rive-wasm`), and the
  signing tool uses libhydrogen (ISC). Keep their notices when you redistribute a build.
- **Trademark.** "Rive" is a trademark of its owner. Don't name or present your build
  as an official Rive product; the kit names builds `rive-<package>-<mode>`, marks the
  package private and states in `FORK.md` that it is unofficial. If you publish a
  build, choose your own name.
- **The `.riv` format.** A file format and a file extension are not copyrightable as
  such, and this format is defined by MIT-licensed code; reading and writing `.riv`
  files is ordinary interoperability.
- This is not legal advice.

## Files

| Path | What |
|---|---|
| `Containerfile` | toolchain stage (cached), build stage (fetch, patch, compile, package), dist stage |
| `Makefile` | `runtime`, `smoke`, `keygen`, `sign`, `verify`, `c-array`, `resign`, `riv-info`, `clean` |
| `scripts/patch.py` | applies a signature mode to the runtime sources |
| `scripts/package.py` | renames the built package, writes `FORK.md` and `fork.json` |
| `scripts/rivsig.py` | finds, extracts and replaces the embedded signature of a `.riv` file |
| `scripts/upstream.py` | latest npm version, and the upstream commits of a version |
| `scripts/status.py` | records checked versions, writes the badge files |
| `test/smoke.py`, `test/smoke.html` | headless Chrome test of a built runtime |
| `upstream.env` | the pinned upstream version |
| `.github/workflows/` | `ci` (fast checks on every push), `upstream` (daily build, test, release) |
| `scripts/riv_schema.py` | extracts property types from the runtime sources (for `rivsig.py`) |
| `tools/rivsign.c` | key generation, signing and verification (libhydrogen) |
