# Run smithub in a Lima VM (optional)

A NixOS VM on your Mac that gets your ActivityWatch data every minute and audits each work session
once it is over. The Mac pushes data into the VM; the VM sees no folders of the Mac.

```text
Mac: ActivityWatch ─ aw-sync ─ ~/ActivityWatchSync ─ rsync over Lima's SSH ─┐
VM:  /var/lib/smithub/sync ─ aw-sync ─ ActivityWatch replica ─ smithub ─ out/, on_session
```

Pieces in this repository:

| Path | What it is |
| --- | --- |
| `templates/vm` (`templates.vm`) | your VM configuration, to create with `nix flake init` and keep wherever you like |
| `lima/smithub.yaml` | Lima template: NixOS image from [nixos-lima](https://github.com/nixos-lima/nixos-lima), no shared folders |
| `nix/module.nix` (`nixosModules.default`) | `services.smithub`: the replica, `aw-sync` and `smithub sessions --finished` on a timer |
| `nix/lima-vm.nix` (`nixosModules.lima-vm`) | the base system of a NixOS guest in Lima |
| `scripts/vm-up.sh` (`nix run .#up`) | create the VM and apply your configuration |
| `scripts/push-activity.sh`, `scripts/install-push.sh` (`nix run .#push`) | push the Mac's data every minute with launchd |

You need Nix and Lima on the Mac; no checkout of this repository.

## 1. ActivityWatch on aw-server-rust

`aw-sync` needs ActivityWatch 0.14 or newer running aw-server-rust. If yours runs the Python
server (the default of the classic app), switch as described in
[Migrating to aw-server-rust](https://docs.activitywatch.net/en/latest/migrating.html): it imports
your existing data on its first start. Back up the old database first.

## 2. Your configuration

```sh
mkdir ~/smithub-vm && cd ~/smithub-vm
nix flake init -t github:sm-th/smithub#vm
```

This writes `flake.nix` and `vm.nix`. Edit `vm.nix`: your buckets, language, model and
`on_session` (see the [configuration keys](../README.md#configure)). The directory is yours and
does not need to be a Git repository; keep it private if it says more about your setup than you want
to share.

## 3. Create the VM

```sh
nix run .#up
```

It starts a Lima instance named `smithub` from `lima/smithub.yaml`, copies your directory into it
and applies it with `nixos-rebuild switch`. The first run downloads the image and builds
aw-server-rust 0.14 inside the VM, which takes a while. Run it again after changing `vm.nix`; to
take a newer smithub, run `nix flake update` first.

Put the model API key where `llm.api_key_file` points, readable only by the VM's user:

```sh
limactl shell smithub -- sh -c 'umask 077; cat > /var/lib/smithub/api-key'
```

Paste the key, press Enter and Ctrl-D.

## 4. Push from the Mac

```sh
nix run .#push
```

Every minute `aw-sync sync` writes the Mac's buckets to `~/ActivityWatchSync` and `rsync` copies the
folder into the VM. launchd runs a copy of the script from `~/Library/Application Support/smithub`;
the log is `~/Library/Logs/smithub-push.log`; `nix run .#push -- --remove` stops it.

The classic ActivityWatch 0.14 app for macOS ships `aw-sync` in `Contents/Resources` (a link to
`Contents/Frameworks/aw-sync`), which is where the script looks. If yours is elsewhere, run
`AW_SYNC=/path/to/aw-sync nix run .#push`.

## 5. Check

```sh
limactl shell smithub -- systemctl status smithub-activitywatch smithub.timer
limactl shell smithub -- journalctl -u smithub -n 50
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

apply it with `scripts/vm-up.sh`, and log in once:

```sh
limactl shell smithub -- sudo tailscale up
```

The VM joins your tailnet as its own device; the Mac does not need Tailscale for this.

## Notes

- **Recreating the VM loses its history.** `limactl delete smithub` deletes the disk with
  `/var/lib/smithub/out`. The replica refills from `~/ActivityWatchSync` on the Mac, the audits
  would be made again (and cost model calls again). Copy them out first:
  `limactl copy -r smithub:/var/lib/smithub/out ./smithub-out`.
- **Isolation.** The template shares no folders, but a Lima VM can reach services on the Mac's
  network through `host.lima.internal`. Treat it as a separate machine you trust, not a sandbox.
- **Updating smithub.** In your configuration directory run `nix flake update smithub` (or edit
  `flake.lock`), then `scripts/vm-up.sh` again.
