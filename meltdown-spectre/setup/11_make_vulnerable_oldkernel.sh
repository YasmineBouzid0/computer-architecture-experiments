#!/usr/bin/env bash
# Run this ON THE VM (phase A). Disables the CPU-vuln mitigations via GRUB, then
# REBOOTS. Kernel 4.19 does NOT understand `mitigations=off` (that flag is 5.2+),
# so we set the explicit pre-5.2 flags. `nopti` (KPTI off) is the one Meltdown needs.
#
# GCP gotcha: cloud images ship /etc/default/grub.d/50-cloudimg-settings.cfg which
# OVERRIDES GRUB_CMDLINE_LINUX. We add a 99- drop-in so ours wins.
set -euo pipefail

FLAGS="nopti nokaslr nospectre_v2 spec_store_bypass_disable=off l1tf=off noibrs noibpb"

echo "Writing GRUB 99- drop-in with: $FLAGS"
sudo tee /etc/default/grub.d/99-meltdown-vuln.cfg >/dev/null <<EOF
GRUB_CMDLINE_LINUX="\$GRUB_CMDLINE_LINUX $FLAGS"
EOF

sudo update-grub
echo
echo "Rebooting now. Reconnect in ~30s, then run 12_run_meltdown_chain.sh"
sudo reboot
