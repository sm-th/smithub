# Run smithub in a Lima VM (optional)

A NixOS VM on your Mac that audits each work session once it is over, reading the Mac's
ActivityWatch. Useful when what smithub needs (a model endpoint, a mail relay, a VPN) should live
in the VM rather than on the Mac.

```text
Mac: ActivityWatch on 127.0.0.1:5600
VM:  smithub ─ 127.0.0.1:5600 ─ forwarded to host.lima.internal:5600 ─ the Mac's ActivityWatch
```

ActivityWatch accepts only requests addressed to localhost (its guard against DNS rebinding), so the
VM forwards its own 127.0.0.1:5600 to the Mac at the TCP level instead of calling
`host.lima.internal` directly.

Pieces in this repository:

| Path | What it is |
| --- | --- |
| `templates/vm` (`templates.vm`) | your VM configuration, to create with `nix flake init` and keep wherever you like |
| `lima/smithub.yaml` | Lima template: NixOS image from [nixos-lima](https://github.com/nixos-lima/nixos-lima), no shared folders |
| `nix/module.nix` (`nixosModules.default`) | `services.smithub`: `smithub sessions --finished` on a timer |
| `nix/lima-vm.nix` (`nixosModules.lima-vm`) | the base system of a NixOS guest in Lima, reading the host's ActivityWatch |
| `scripts/vm-up.sh` (`nix run .#up`) | create the VM and apply your configuration |

You need Nix and Lima on the Mac (`nix run .#up` brings its own Lima); no checkout of this
repository.

## 1. Your configuration

```sh
mkdir ~/smithub-vm && cd ~/smithub-vm
nix flake init -t github:sm-th/smithub#vm
```

This writes `flake.nix` and `vm.nix`. Edit `vm.nix`: your buckets, language, model and
`on_session` (see the [configuration keys](../README.md#configure)). The directory is yours and
does not need to be a Git repository; keep it private if it says more about your setup than you want
to share.

## 2. Create the VM

```sh
nix run .#up
```

It starts a Lima instance named `smithub` from `lima/smithub.yaml`, copies your directory into it
and applies it with `nixos-rebuild switch`. The first run downloads the image, which takes a while.
Run it again after changing `vm.nix`; to take a newer smithub, run `nix flake update` first.

Put the model API key where `llm.api_key_file` points, readable only by the VM's user:

```sh
limactl shell smithub -- sh -c 'umask 077; cat > /var/lib/smithub/api-key'
```

Paste the key, press Enter and Ctrl-D.

## 3. Check

The VM must see the Mac's ActivityWatch, not one of its own. The `device_id` here should be the
one `curl -s localhost:5600/api/0/info` shows on the Mac:

```sh
limactl shell smithub -- curl -s localhost:5600/api/0/info
limactl shell smithub -- systemctl status smithub.timer --no-pager
limactl shell smithub -- journalctl -u smithub -n 50 --no-pager
limactl shell smithub -- ls /var/lib/smithub/out
```

A session shows up in `out/` once you have been away for `session_break_minutes` and the models have
answered.

## Optional: Tailscale

To reach your own services from the VM (a model server, a mail relay that `on_session` uses), add
to `vm.nix`:

```nix
services.tailscale.enable = true;
```

apply it with `nix run .#up`, and log in once:

```sh
limactl shell smithub -- sudo tailscale up --hostname smithub
```

The VM joins your tailnet as its own device; the Mac does not need Tailscale for this.

## Notes

- **The VM can change your ActivityWatch data.** ActivityWatch's API has no authentication, and the
  VM reaches it like any program on the Mac does: it can read, change and delete events. Run only
  smithub and what it needs in this VM.
- **Recreating the VM loses its history.** `limactl delete smithub` deletes `/var/lib/smithub/out`;
  the audits would be made again (and cost model calls again). Copy them out first:
  `limactl copy -r smithub:/var/lib/smithub/out ./smithub-out`.
