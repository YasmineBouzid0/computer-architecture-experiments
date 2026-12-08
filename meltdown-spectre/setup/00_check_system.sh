#!/usr/bin/env bash
# Record the CPU, kernel, microcode and mitigation state of the test system.
# Run this FIRST, inside the Linux VM / machine you will attack on.
# Output is both printed and saved to ../logs/system_info.txt
set -euo pipefail
cd "$(dirname "$0")"
OUT=../logs/system_info.txt
mkdir -p ../logs
{
  echo "===== date ====="; date -u
  echo; echo "===== uname ====="; uname -a
  echo; echo "===== /etc/os-release ====="; cat /etc/os-release 2>/dev/null || true
  echo; echo "===== CPU ====="; lscpu 2>/dev/null || grep -m1 'model name' /proc/cpuinfo
  echo; echo "===== microcode ====="; grep -m1 microcode /proc/cpuinfo || true
  echo; echo "===== kernel cmdline (boot flags) ====="; cat /proc/cmdline
  echo; echo "===== kernel mitigation status (/sys/devices/system/cpu/vulnerabilities) ====="
  for f in /sys/devices/system/cpu/vulnerabilities/*; do
    printf '%-24s %s\n' "$(basename "$f"):" "$(cat "$f")"
  done
} | tee "$OUT"
echo
echo "Saved to $OUT"
