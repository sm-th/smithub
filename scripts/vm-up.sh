#!/bin/sh
# Create a smithub VM with Lima and apply a NixOS configuration from a flake on this machine.
#
#   scripts/vm-up.sh <instance> <flake directory> <configuration>
#   scripts/vm-up.sh smithub . example-aarch64      # the example from this repository
#
# The flake directory is copied into the VM (the VM sees no host folders) and applied with
# nixos-rebuild. Run it again to apply a changed configuration to an existing VM.
set -eu

instance=${1:?usage: vm-up.sh <instance> <flake directory> <configuration>}
flake=${2:?usage: vm-up.sh <instance> <flake directory> <configuration>}
name=${3:?usage: vm-up.sh <instance> <flake directory> <configuration>}
template=$(cd "$(dirname "$0")/.." && pwd)/lima/smithub.yaml

if ! limactl list --quiet | grep -qx "$instance"; then
  limactl start --name "$instance" --tty=false "$template"
fi

limactl shell "$instance" -- rm -rf /tmp/smithub-config
limactl copy -r "$flake" "$instance:/tmp/smithub-config"
limactl shell "$instance" -- sudo nixos-rebuild switch --flake "/tmp/smithub-config#$name"
