#!/usr/bin/bash
# Runs inside the builder container. See ../build-local.sh for the contract.
#
# Builds the FEX that Steam's FEX compatibility tool runs (BUILD_STEAM_SUPPORT),
# staged in the tool's own layout so armada-eac can swap it in file by file.
set -euxo pipefail

source ./BASE.env

rm -rf out src stage
mkdir -p out

dnf -y install --skip-unavailable git-core cmake ninja-build clang lld llvm python3 tar gzip

git clone --depth 1 --branch "${FEX_EAC_TAG}" "${FEX_EAC_REPO}" src
test "$(git -C src rev-parse HEAD)" = "${FEX_EAC_COMMIT}"

# What a Steam-mode build without thunks, tests or FEXConfig needs.
git -C src submodule update --init --recursive --depth 1 -- \
    Source/Common/cpp-optparse External/fmt External/drm-headers External/xxhash \
    External/jemalloc_glibc External/range-v3 External/unordered_dense External/rpmalloc

# Thunks stay Valve's: only the binaries and their config files are replaced.
cmake -S src -B src/build -G Ninja \
    -DCMAKE_BUILD_TYPE=Release \
    -DCMAKE_C_COMPILER=clang \
    -DCMAKE_CXX_COMPILER=clang++ \
    -DUSE_LINKER=lld \
    -DBUILD_STEAM_SUPPORT=ON \
    -DBUILD_TESTING=OFF \
    -DBUILD_THUNKS=OFF \
    -DBUILD_FEXCONFIG=OFF \
    -DENABLE_LTO=OFF \
    -DENABLE_ASSERTIONS=OFF \
    -DTUNE_ARCH="${FEX_EAC_TUNE_ARCH}" \
    -DTUNE_CPU="${FEX_EAC_TUNE_CPU}" \
    -DCMAKE_CXX_SCAN_FOR_MODULES=OFF \
    -DCMAKE_INSTALL_PREFIX=/usr

cmake --build src/build --target FEX FEXBash FEXGetConfig FEXOfflineCompiler FEXServer \
    FEXServerManager FEXpidof FEXCompatTool
DESTDIR="${PWD}/stage" cmake --install src/build --component Runtime --strip

for f in FEXCompatTool VERSIONS.txt ConfigTemplate.json \
         usr/bin/FEX usr/bin/FEXBash usr/bin/FEXGetConfig usr/bin/FEXOfflineCompiler \
         usr/bin/FEXServer usr/bin/FEXServerManager usr/bin/FEXpidof; do
    test -s "stage/${f}"
done
grep -q "^FEX describe" stage/VERSIONS.txt

tar --owner=0 --group=0 -C stage -czf out/fex-eac.tar.gz .
