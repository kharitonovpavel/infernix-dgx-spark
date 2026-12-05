#!/usr/bin/env bash
# Baut infernix-serve (und den Benchmark) für den DGX Spark im Container infernix-deps:local.
#
#   kigilde/build.sh            # voller Build, -j 8, 32 GiB Container
#   JOBS=2 MEM=12g kigilde/build.sh   # neben einer laufenden Engine (nur inkrementell sinnvoll)
#
# Wichtig: Das Repo wird unter seinem echten Host-Pfad in den Container gehängt. CMake
# merkt sich absolute Pfade; mit einem anderen Pfad (z. B. /src) baut ninja beim nächsten
# Mal alles neu oder bricht ab.
set -euo pipefail
REPO="$(cd "$(dirname "$0")/.." && pwd)"
JOBS="${JOBS:-8}"
MEM="${MEM:-32g}"

docker image inspect infernix-deps:local >/dev/null 2>&1 ||
  docker build -t infernix-deps:local -f "$REPO/kigilde/Dockerfile.deps" "$REPO/kigilde"

docker run --rm --name infernix-build --memory "$MEM" --memory-swap "$MEM" --cpus 12 \
  -v "$REPO:$REPO" -w "$REPO" infernix-deps:local bash -lc "
    [ -f build-native/build.ninja ] || cmake -S . -B build-native -G Ninja -DCMAKE_BUILD_TYPE=Release \
      -DCMAKE_CUDA_ARCHITECTURES=121a -DINFERNIX_BUILD_APPS=ON -DBUILD_TESTING=OFF -DINFERNIX_BUILD_BENCHMARKS=ON
    ninja -C build-native -j $JOBS infernix infernix-serve infernix_bench"
echo "fertig: $REPO/build-native/apps/infernix-serve"
