#!/usr/bin/bash
# Runs inside the builder container. See ../build-local.sh for the contract.
set -euxo pipefail

rm -rf out build
mkdir -p out build

dnf -y install gcc glslang vulkan-loader-devel vulkan-headers

glslangValidator -V --target-env vulkan1.1 --vn stress_spv -o build/stress_spv.h src/stress.comp
gcc -O2 -Wall -Wextra -Werror -std=gnu11 -Ibuild -o out/armada-stress src/armada-stress.c -lvulkan -lpthread
