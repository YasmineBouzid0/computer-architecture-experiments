#!/usr/bin/env bash
# Run this ON YOUR MAC. Creates a disposable GCP VM on an OLD kernel (Debian 10,
# kernel 4.19) so IAIK/meltdown's libkdump works and the secret/physical_reader
# chain (which hung on kernel 6.8) can complete.
#
# Why these choices:
#   - debian-10-buster  -> kernel 4.19, the era libkdump was written for
#   - --min-cpu-platform "Intel Haswell" -> guarantees rdtscp/clflush, no TSX quirks
#   - n1-standard-4 (4 vCPU) -> attack loops won't starve sshd
set -euo pipefail

VM=meltdown-oldkernel
ZONE=us-central1-a
IMAGE=debian-10-buster-v20240611      # pinned (family is deprecated); kernel 4.19
IMAGE_PROJECT=debian-cloud

echo "Creating $VM in $ZONE from $IMAGE ..."
gcloud compute instances create "$VM" \
  --zone="$ZONE" \
  --machine-type=n1-standard-4 \
  --min-cpu-platform="Intel Haswell" \
  --image="$IMAGE" \
  --image-project="$IMAGE_PROJECT" \
  --boot-disk-size=20GB

echo
echo "SSH in with:"
echo "  gcloud compute ssh $VM --zone=$ZONE"
echo
echo "When finished, DELETE everything (stops billing) with:"
echo "  gcloud compute instances delete $VM --zone=$ZONE --quiet"
