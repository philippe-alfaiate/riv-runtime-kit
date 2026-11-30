# riv-runtime-kit: build the Rive web runtime (an @rive-app/canvas equivalent)
# with your own script/shader signature policy. See README.md.
#
#   make runtime SIGNATURE=none      # or custom / rive
#   make keygen                      # once, before SIGNATURE=custom
#   make sign IN=payload OUT=payload.sig

SHELL := /bin/bash
.DEFAULT_GOAL := help

# ---- settings (override on the command line) ----------------------------------
SIGNATURE   ?= none
# Upstream package: canvas, canvas-lite, canvas-single, webgl2
PACKAGE     ?= canvas
PKG_NAME    ?= rive-$(PACKAGE)-$(SIGNATURE)
KEY_DIR     ?= keys
SECRET_KEY  ?= $(KEY_DIR)/riv-signing.secret
PUBLIC_KEY  ?= $(KEY_DIR)/riv-signing.public
# Container engine (podman or docker) and extra options for it, e.g. separate
# storage for rootless podman without a subuid range (see README).
ENGINE      ?= podman
ENGINE_OPTS ?=
BASE_IMAGE  ?= docker.io/library/node:22-trixie
# Extra options for the build command itself (e.g. --no-cache, cache flags).
BUILD_OPTS  ?=

# Pinned upstream version: RIVE_VERSION, RIVE_WASM_REF (the rive-wasm release
# tag's commit), RIVE_RUNTIME_REF (its rive-runtime submodule commit) and
# EMSDK_VERSION. Kept up to date by the upstream workflow.
include upstream.env
RIVE_WASM_URL    ?= https://github.com/rive-app/rive-wasm.git
RIVE_RUNTIME_URL ?= https://github.com/rive-app/rive-runtime.git
# libhydrogen fork and commit the runtime links (for the signing tool).
HYDROGEN_URL     ?= https://github.com/luigi-rosso/libhydrogen.git
HYDROGEN_REF     ?= 4c298c5e3012d891b8b375c6dd215f580a36ed60

# ---- paths ---------------------------------------------------------------------
BUILD    := build
HYDROGEN := $(BUILD)/libhydrogen
RIVSIGN  := $(BUILD)/rivsign
HEADERS  := $(BUILD)/rive-runtime
SCHEMA   := $(BUILD)/schema.json
DIST     := dist/$(PKG_NAME)

ifeq ($(filter $(SIGNATURE),none custom rive),)
$(error SIGNATURE must be none, custom or rive)
endif

.PHONY: help runtime smoke keygen sign verify c-array resign riv-info clean

help:
	@echo "riv-runtime-kit"
	@echo "  make runtime SIGNATURE=none     scripts/shaders run without a signature check"
	@echo "  make runtime SIGNATURE=custom   only content signed with your key runs (make keygen first)"
	@echo "  make runtime SIGNATURE=rive     upstream behaviour: only Rive-signed content runs"
	@echo "                                  -> dist/rive-<package>-<mode>/"
	@echo "  make smoke SIGNATURE=...        test the built runtime in headless Chrome"
	@echo "  make keygen                     create $(SECRET_KEY) + $(PUBLIC_KEY)"
	@echo "  make sign IN=f OUT=f.sig        sign bytes with your secret key"
	@echo "  make verify IN=f SIG=f.sig      check a signature with your public key"
	@echo "  make c-array                    print your public key as C bytes"
	@echo "  make resign IN=a.riv OUT=b.riv  re-sign a file's embedded scripts/shaders with your key"
	@echo "  make riv-info IN=a.riv          show a file's embedded scripts/shaders and signature"
	@echo "  make clean"
	@echo "Upstream: Rive $(RIVE_VERSION) (rive-wasm $(RIVE_WASM_REF), rive-runtime $(RIVE_RUNTIME_REF))"
	@echo "Settings: PACKAGE=$(PACKAGE) ENGINE=$(ENGINE) BASE_IMAGE=$(BASE_IMAGE)"

# ---- runtime -------------------------------------------------------------------
runtime:
	@mkdir -p .kit && : > .kit/public.key
	@if [ "$(SIGNATURE)" = custom ]; then \
	  [ -f "$(PUBLIC_KEY)" ] || { echo "No $(PUBLIC_KEY): run 'make keygen' first (or set PUBLIC_KEY=...)"; exit 1; }; \
	  cp "$(PUBLIC_KEY)" .kit/public.key; fi
	@echo "==> building $(PKG_NAME) from Rive $(RIVE_VERSION) (SIGNATURE=$(SIGNATURE)); the first run downloads the toolchain and takes a while"
	$(ENGINE) $(ENGINE_OPTS) build $(BUILD_OPTS) -f Containerfile --target dist \
	  --build-arg BASE_IMAGE=$(BASE_IMAGE) --build-arg EMSDK_VERSION=$(EMSDK_VERSION) \
	  --build-arg RIVE_WASM_URL=$(RIVE_WASM_URL) --build-arg RIVE_WASM_REF=$(RIVE_WASM_REF) \
	  --build-arg RIVE_RUNTIME_URL=$(RIVE_RUNTIME_URL) --build-arg RIVE_RUNTIME_REF=$(RIVE_RUNTIME_REF) \
	  --build-arg SIGNATURE=$(SIGNATURE) --build-arg PACKAGE=$(PACKAGE) --build-arg PKG_NAME=$(PKG_NAME) \
	  --output type=local,dest=dist .
	@rm -f .kit/public.key
	@echo "==> done: $(DIST)/ (use it like @rive-app/$(PACKAGE))"

# Loads the built runtime in headless Chrome with a scripted test file from the
# runtime's own test assets (original, tampered, and re-signed if you have a key).
SMOKE_ASSET := $(HEADERS)/tests/unit_tests/assets/script_path_effects_test.riv
smoke: $(SCHEMA) $(RIVSIGN)
	python3 -I test/smoke.py "$(DIST)" $(SIGNATURE) "$(SMOKE_ASSET)" $(SCHEMA) \
	  $(if $(wildcard $(SECRET_KEY)),$(RIVSIGN) "$(SECRET_KEY)")

# ---- signing tool --------------------------------------------------------------
$(HYDROGEN)/hydrogen.c:
	@mkdir -p "$(HYDROGEN)" && cd "$(HYDROGEN)" && git init -q \
	  && git remote add origin "$(HYDROGEN_URL)" \
	  && git fetch -q --depth 1 origin "$(HYDROGEN_REF)" && git checkout -q --detach FETCH_HEAD

$(RIVSIGN): tools/rivsign.c $(HYDROGEN)/hydrogen.c
	$(CC) -O2 -Wall -I$(HYDROGEN) -o $@ tools/rivsign.c $(HYDROGEN)/hydrogen.c

keygen: $(RIVSIGN)
	@if [ -e "$(SECRET_KEY)" ]; then echo "$(SECRET_KEY) already exists; refusing to overwrite it"; exit 1; fi
	@mkdir -p "$(KEY_DIR)" && chmod 700 "$(KEY_DIR)"
	$(RIVSIGN) keygen "$(SECRET_KEY)" "$(PUBLIC_KEY)"
	@echo "==> wrote $(SECRET_KEY) (keep it private, never commit it) and $(PUBLIC_KEY)"

sign: $(RIVSIGN)
	@[ -n "$(IN)" ] && [ -n "$(OUT)" ] || { echo "usage: make sign IN=file OUT=file.sig"; exit 1; }
	$(RIVSIGN) sign "$(SECRET_KEY)" "$(IN)" "$(OUT)"

verify: $(RIVSIGN)
	@[ -n "$(IN)" ] && [ -n "$(SIG)" ] || { echo "usage: make verify IN=file SIG=file.sig"; exit 1; }
	$(RIVSIGN) verify "$(PUBLIC_KEY)" "$(IN)" "$(SIG)"

c-array: $(RIVSIGN)
	$(RIVSIGN) c-array "$(PUBLIC_KEY)"

# ---- re-signing .riv files ----------------------------------------------------
# Schema (property types) from the pinned runtime, to walk .riv files.
$(SCHEMA): scripts/riv_schema.py upstream.env
	@if [ ! -d "$(HEADERS)/.git" ]; then mkdir -p "$(HEADERS)" && cd "$(HEADERS)" && git init -q \
	  && git remote add origin "$(RIVE_RUNTIME_URL)"; fi
	@cd "$(HEADERS)" && git fetch -q --depth 1 origin "$(RIVE_RUNTIME_REF)" && git checkout -q --detach FETCH_HEAD
	python3 -I scripts/riv_schema.py "$(HEADERS)" $@

riv-info: $(SCHEMA)
	@[ -n "$(IN)" ] || { echo "usage: make riv-info IN=file.riv"; exit 1; }
	@python3 -I scripts/rivsig.py $(SCHEMA) info "$(IN)"

resign: $(RIVSIGN) $(SCHEMA)
	@[ -n "$(IN)" ] && [ -n "$(OUT)" ] || { echo "usage: make resign IN=in.riv OUT=out.riv"; exit 1; }
	python3 -I scripts/rivsig.py $(SCHEMA) payload "$(IN)" $(BUILD)/payload.bin
	$(RIVSIGN) sign "$(SECRET_KEY)" $(BUILD)/payload.bin $(BUILD)/payload.sig
	python3 -I scripts/rivsig.py $(SCHEMA) setsig "$(IN)" $(BUILD)/payload.sig "$(OUT)"
	$(RIVSIGN) verify "$(PUBLIC_KEY)" $(BUILD)/payload.bin $(BUILD)/payload.sig
	@rm -f $(BUILD)/payload.bin $(BUILD)/payload.sig
	@echo "==> $(OUT) is signed with $(PUBLIC_KEY)"

clean:
	rm -rf dist $(BUILD) .kit
