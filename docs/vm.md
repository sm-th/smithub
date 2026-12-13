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
| `lima/smithub.yaml` | Lima template: NixOS image from [nixos-lima](https://github.com/nixos-lima/nixos-lima), no shared folders |
| `nix/module.nix` (`nixosModules.default`) | `services.smithub`: the replica, `aw-sync` and `smithub sessions --finished` on a timer |
| `nix/lima-vm.nix` (`nixosModules.lima-vm`) | the base system of a NixOS guest in Lima |
| `nix/example.nix` | an example VM configuration to copy |
| `scripts/vm-up.sh` | create the VM and apply your configuration, in one command |
| `scripts/push-activity.sh`, `scripts/install-push.sh` | push the Mac's data every minute with launchd |

## 1. ActivityWatch on aw-server-rust

`aw-sync` needs ActivityWatch 0.14 or newer running aw-server-rust. If yours runs the Python
server (the default of the classic app), switch as described in
[Migrating to aw-server-rust](https://docs.activitywatch.net/en/latest/migrating.html): it imports
your existing data on its first start. Back up the old database first.

## 2. Your configuration

Make a directory with two files. `flake.nix`:

```nix
{
  inputs = {
    smithub.url = "github:sm-th/smithub";
    nixpkgs.follows = "smithub/nixpkgs";
    nixos-lima.follows = "smithub/nixos-lima";
  };
  outputs = { smithub, nixpkgs, nixos-lima, ... }: {
    nixosConfigurations.vm = nixpkgs.lib.nixosSystem {
      system = "aarch64-linux"; # x86_64-linux on an Intel Mac
      modules = [
        nixos-lima.nixosModules.lima
        smithub.nixosModules.lima-vm
        smithub.nixosModules.default
        ./vm.nix
      ];
    };
  };
}
```

and `vm.nix`, a copy of [`nix/example.nix`](../nix/example.nix) with your buckets, language, model
and `on_session`. See the [configuration keys](../README.md#configure). This directory is yours:
keep it private if it says more about your setup than you want to share.

## 3. Create the VM

From a checkout of this repository:

```sh
scripts/vm-up.sh smithub ~/my-smithub-vm vm
```

It starts a Lima instance named `smithub` from `lima/smithub.yaml`, copies your directory into it
and applies it with `nixos-rebuild switch`. The first run downloads the image and builds
aw-server-rust 0.14 inside the VM, which takes a while. Run the same command after changing your
configuration.

Put the model API key where `llm.api_key_file` points, readable only by the VM's user:

```sh
limactl shell smithub -- sh -c 'umask 077; cat > /var/lib/smithub/api-key'
```

Paste the key, press Enter and Ctrl-D.

## 4. Push from the Mac

The classic ActivityWatch 0.14 app for macOS ships `aw-sync` in `Contents/Resources` (a link to
`Contents/Frameworks/aw-sync`), which is where the script looks; set `AW_SYNC` if yours is
elsewhere. Then install the push:

```sh
ls -l /Applications/ActivityWatch.app/Contents/Resources/aw-sync
scripts/install-push.sh smithub
```

Every minute `aw-sync sync` writes the Mac's buckets to `~/ActivityWatchSync` and `rsync` copies the
folder into the VM. The log is `~/Library/Logs/smithub-push.log`; `scripts/install-push.sh --remove`
stops it.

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
