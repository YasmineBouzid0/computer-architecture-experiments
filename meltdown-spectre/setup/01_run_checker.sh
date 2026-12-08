#!/usr/bin/env bash
# Run the community spectre-meltdown-checker against this system.
# This is the same tool the example report used. It reports, per CVE, whether
# the system is vulnerable (KO) or protected (OK).
#   CVE-2017-5753  Spectre v1  (bounds check bypass)
#   CVE-2017-5715  Spectre v2  (branch target injection)
#   CVE-2017-5754  Meltdown    (rogue data cache load)
#   CVE-2018-3640  Spectre v3a (rogue system register read)
#   CVE-2018-3639  Spectre v4  (speculative store bypass)
# Output saved to ../logs/checker_<kernel>.txt
set -euo pipefail
cd "$(dirname "$0")"
mkdir -p ../logs
WORK=../poc/spectre-meltdown-checker
if [ ! -d "$WORK" ]; then
  git clone --depth 1 https://github.com/speed47/spectre-meltdown-checker.git "$WORK"
fi
KREL=$(uname -r)
OUT="../logs/checker_${KREL}.txt"
# --explain prints a human-readable explanation of each result for the report.
sudo "$WORK/spectre-meltdown-checker.sh" --explain | tee "$OUT"
echo
echo "Saved to $OUT"
