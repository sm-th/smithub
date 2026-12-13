#!/bin/sh
# Create a smithub VM with Lima and apply a NixOS configuration from a flake on this machine.
#
#   scripts/vm-up.sh <instance> <flake directory> <configuration>
#   scripts/vm-up.sh smithub . example-aarch64      # the example from this repository
#
# `nix run .#up` in a flake made from the template runs this. The flake directory is copied into
# the VM (the VM sees no host folders) and applied with nixos-rebuild. Run it again to apply a
# changed configuration to an existing VM.
set -eu

instance=${1:?usage: vm-up.sh <instance> <flake directory> <configuration>}
flake=${2:?usage: vm-up.sh <instance> <flake directory> <configuration>}
name=${3:?usage: vm-up.sh <instance> <flake directory> <configuration>}
template=$(cd "$(dirname "$0")/.." && pwd)/lima/smithub.yaml

if ! limactl list --quiet | grep -qx "$instance"; then
  limactl start --name "$instance" --tty=false "$template"
elif [ "$(limactl list --format '{{.Status}}' "$instance")" != "Running" ]; then
  limactl start "$instance"
fi

# A copy from the Nix store is read-only; make it writable so it can be replaced and locked.
limactl shell "$instance" -- sh -c 'chmod -R u+w /tmp/smithub-config 2>/dev/null; rm -rf /tmp/smithub-config'
limactl copy -r "$flake" "$instance:/tmp/smithub-config"
limactl shell "$instance" -- chmod -R u+w /tmp/smithub-config
limactl shell "$instance" -- sudo nixos-rebuild switch --flake "/tmp/smithub-config#$name"
