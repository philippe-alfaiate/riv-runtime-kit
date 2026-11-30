# riv-runtime-kit: build the Rive web runtime with your own script/shader
# signature policy. Driven by the Makefile; see README.md.
#
# Stage "toolchain" is cached: Emscripten and premake download once.
# Stage "build" fetches pinned upstream sources, patches, compiles, packages.
# Stage "dist" holds only the result (exported with --output).

ARG BASE_IMAGE=docker.io/library/node:22-trixie

# ---- toolchain -----------------------------------------------------------------
FROM ${BASE_IMAGE} AS toolchain
# Debian trixie: upstream's prebuilt premake5 needs glibc >= 2.38.
ARG EMSDK_VERSION=4.0.23
ARG PREMAKE_URL=https://github.com/premake/premake-core/releases/download/v5.0.0-beta7/premake-5.0.0-beta7-linux.tar.gz
# Rootless builds without a subuid range cannot chown; archives must not try.
ENV TAR_OPTIONS=--no-same-owner
RUN git clone --depth 1 https://github.com/emscripten-core/emsdk.git /opt/emsdk \
 && cd /opt/emsdk \
 && ./emsdk install "${EMSDK_VERSION}" \
 && ./emsdk activate "${EMSDK_VERSION}" \
 && rm -rf /opt/emsdk/downloads
RUN curl -fsSL "${PREMAKE_URL}" | tar -xz -C /usr/local/bin ./premake5 \
 && premake5 --version

# ---- build ---------------------------------------------------------------------
FROM toolchain AS build
ARG EMSDK_VERSION=4.0.23
ARG RIVE_WASM_URL
ARG RIVE_WASM_REF
ARG RIVE_RUNTIME_URL
ARG RIVE_RUNTIME_REF
WORKDIR /work

# Pinned sources (a layer per ref pair, reused across signature modes).
RUN set -e; \
    fetch() { mkdir -p "$2" && git -C "$2" init -q && git -C "$2" remote add origin "$1" \
              && git -C "$2" fetch -q --depth 1 origin "$3" && git -C "$2" checkout -q --detach FETCH_HEAD; }; \
    fetch "${RIVE_WASM_URL}" rive-wasm "${RIVE_WASM_REF}"; \
    fetch "${RIVE_RUNTIME_URL}" rive-wasm/wasm/submodules/rive-runtime "${RIVE_RUNTIME_REF}"; \
    # upstream's get_emcc.sh installs emsdk here unless it already exists
    mkdir -p rive-wasm/wasm/bin && ln -s /opt/emsdk "rive-wasm/wasm/bin/emsdk_${EMSDK_VERSION}"; \
    cd rive-wasm/js && npm ci --no-audit --no-fund

ARG SIGNATURE=none
ARG PACKAGE=canvas
ARG PKG_NAME=rive-canvas-none
COPY scripts/ /kit/scripts/
# Only the PUBLIC key enters the build (an empty file unless SIGNATURE=custom).
COPY .kit/public.key /kit/public.key
RUN set -e; \
    RT=rive-wasm/wasm/submodules/rive-runtime; \
    if [ "${SIGNATURE}" = custom ]; then \
      python3 -I /kit/scripts/patch.py "$RT" custom /kit/public.key; \
    else \
      python3 -I /kit/scripts/patch.py "$RT" "${SIGNATURE}"; \
    fi; \
    git -C "$RT" diff --stat
RUN cd rive-wasm/js && ./build.sh -r "${PACKAGE}"
RUN set -e; \
    NPM_DIR="$(echo "${PACKAGE}" | tr - _)"; \
    mkdir -p "/out/${PKG_NAME}"; \
    cp -r "rive-wasm/js/npm/${NPM_DIR}/." "/out/${PKG_NAME}/"; \
    KEY=""; [ "${SIGNATURE}" = custom ] && KEY=/kit/public.key; \
    python3 -I /kit/scripts/package.py "/out/${PKG_NAME}" "${PKG_NAME}" "${SIGNATURE}" \
      "${RIVE_WASM_REF}" "${RIVE_RUNTIME_REF}" $KEY

# ---- dist ----------------------------------------------------------------------
FROM scratch AS dist
COPY --from=build /out/ /
