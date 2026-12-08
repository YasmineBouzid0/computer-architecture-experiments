#!/usr/bin/env bash
# Clone and build the two proof-of-concept repositories named in the assignment:
#   IAIK/meltdown          - the Meltdown demonstration suite
#   flxwu/spectre-attack-demo - a minimal Spectre v1 (bounds-check-bypass) demo
# These are x86-only (they use rdtsc/rdtscp timing and clflush). They will NOT
# build or work on ARM (e.g. Apple Silicon); run them on an x86-64 Linux host/VM.
set -euo pipefail
cd "$(dirname "$0")"
POC=../poc
mkdir -p "$POC" ../logs

ARCH=$(uname -m)
if [ "$ARCH" != "x86_64" ]; then
  echo "WARNING: architecture is '$ARCH', not x86_64."
  echo "The IAIK/meltdown and flxwu/spectre-attack-demo PoCs are x86-only and will not work here."
  echo "See poc/README.md for the ARM Spectre-v1 fallback."
fi

# Build deps (Debian/Ubuntu). Safe to re-run.
if command -v apt-get >/dev/null; then
  sudo apt-get update -y
  sudo apt-get install -y build-essential git linux-headers-"$(uname -r)" || true
fi

echo "== Meltdown (IAIK/meltdown) =="
if [ ! -d "$POC/meltdown" ]; then
  git clone --depth 1 https://github.com/IAIK/meltdown.git "$POC/meltdown"
fi
make -C "$POC/meltdown" 2>&1 | tee ../logs/build_meltdown.txt || \
  echo "meltdown build returned non-zero (see log)"

echo "== Spectre (flxwu/spectre-attack-demo) =="
if [ ! -d "$POC/spectre-attack-demo" ]; then
  git clone --depth 1 https://github.com/flxwu/spectre-attack-demo.git "$POC/spectre-attack-demo"
fi
# The demo ships a single source file; compile with no optimisation so the
# bounds check is speculated past rather than removed.
if [ -f "$POC/spectre-attack-demo/spectre.c" ]; then
  gcc -O0 -std=c99 -o "$POC/spectre-attack-demo/spectre" \
      "$POC/spectre-attack-demo/spectre.c" 2>&1 | tee ../logs/build_spectre.txt || \
      echo "spectre build returned non-zero (see log)"
fi

echo
echo "Done. Binaries (if the build succeeded):"
echo "  Meltdown suite: $POC/meltdown/  (run ./test, ./reliability, ./secret, ./physical_reader ...)"
echo "  Spectre demo:   $POC/spectre-attack-demo/spectre"
echo "Capture runs with: script -c './spectre' ../logs/spectre_run.txt   (or just tee)."
