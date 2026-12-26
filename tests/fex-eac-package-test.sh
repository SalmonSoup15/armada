#!/usr/bin/env bash

set -euo pipefail

ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
PKG="$ROOT/packages/fex-eac"

fail() {
    echo "fex-eac-package-test: $*" >&2
    exit 1
}

source "$PKG/BASE.env"
[[ "$FEX_EAC_COMMIT" =~ ^[0-9a-f]{40}$ ]] || fail "FEX_EAC_COMMIT is not a full commit"
[[ "$FEX_EAC_TAG" =~ ^eac-[0-9]+\.[0-9]+$ ]] || fail "unexpected tag $FEX_EAC_TAG"

# The tuning spells toolchain.env's baseline in FEX's options.
source "$ROOT/packages/toolchain.env"
[[ "$ARMADA_MARCH" == "-march=$FEX_EAC_TUNE_ARCH -mtune=$FEX_EAC_TUNE_CPU" ]] ||
    fail "FEX_EAC_TUNE_* no longer match ARMADA_MARCH ($ARMADA_MARCH)"

# build.sh checks the stage has every file armada_eac swaps, and nothing it does not.
built=$(grep -oE '(usr/bin/)?FEX[A-Za-z]*|VERSIONS\.txt|ConfigTemplate\.json' \
    <(sed -n '/^for f in/,/; do$/p' "$PKG/build.sh") | sort -u)
swapped=$(PYTHONPATH="$ROOT/system_files/usr/lib/armada" python3 -c \
    'import armada_eac; print("\n".join(armada_eac.SWAPPED))' | sort -u)
[[ "$built" == "$swapped" ]] || fail "build.sh checks $(echo $built) but armada_eac swaps $(echo $swapped)"

# Wired into both builds.
grep -q '^FROM builder-base AS pkg-fex-eac$' "$ROOT/packages/Containerfile" || fail "no package stage"
grep -q '^ARG FEX_EAC_REF$' "$ROOT/Containerfile" || fail "no image build arg"
grep -q 'from=fex-eac,source=/,target=/packages/fex-eac' "$ROOT/Containerfile" || fail "not mounted in the image build"
grep -q 'fex-eac.tar.gz -C /usr/lib/armada/fex-eac' "$ROOT/build_files/12-armada-packages.sh" || fail "not installed"

bash -n "$PKG/build.sh"
printf 'fex-eac package tests passed\n'
