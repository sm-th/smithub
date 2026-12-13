{
  description = "smithub: an audit of what you did in each work session, from ActivityWatch data";

  inputs = {
    nixpkgs.url = "github:NixOS/nixpkgs/nixos-26.11";
    nixos-lima = {
      url = "github:nixos-lima/nixos-lima";
      inputs.nixpkgs.follows = "nixpkgs";
    };
  };

  outputs = { self, nixpkgs, nixos-lima }:
    let
      lib = nixpkgs.lib;
      systems = [ "aarch64-linux" "x86_64-linux" "aarch64-darwin" "x86_64-darwin" ];
      forAll = f: lib.genAttrs systems (system: f nixpkgs.legacyPackages.${system});
      lima = system: lib.nixosSystem {
        inherit system;
        modules = [
          nixos-lima.nixosModules.lima
          self.nixosModules.lima-vm
          self.nixosModules.default
          ./templates/vm/vm.nix
        ];
      };
    in
    {
      packages = forAll (pkgs: {
        default = self.packages.${pkgs.stdenv.hostPlatform.system}.smithub;
        smithub = pkgs.callPackage ./nix/package.nix { };
      } // lib.optionalAttrs pkgs.stdenv.hostPlatform.isLinux {
        aw-server-rust = pkgs.callPackage ./nix/aw-server-rust.nix { };
      });

      # services.smithub: an ActivityWatch replica fed by aw-sync, and smithub on a timer.
      nixosModules.default = import ./nix/module.nix self;
      # The base system of a NixOS guest in a Lima VM (use together with nixos-lima's module).
      nixosModules.lima-vm = ./nix/lima-vm.nix;

      # `nix flake init -t github:sm-th/smithub#vm`: your own VM configuration, kept wherever you like.
      templates.vm = {
        path = ./templates/vm;
        description = "A smithub VM in Lima: your configuration, with `nix run .#up` and `nix run .#push`";
      };

      # Apps for a VM configuration flake: `up` creates or updates the Lima VM from it, with Lima
      # from nixpkgs so it does not depend on what is on PATH; `push` makes this machine push its
      # ActivityWatch data into the VM every minute (`-- --remove` stops).
      lib.vmApps = { config, instance ? "smithub", configuration ? "vm" }: forAll (pkgs:
        let
          app = name: runtimeInputs: text: {
            type = "app";
            program = lib.getExe (pkgs.writeShellApplication { inherit name runtimeInputs text; });
          };
        in
        {
          up = app "smithub-vm-up" [ pkgs.lima ] ''exec sh ${self}/scripts/vm-up.sh ${instance} ${config} ${configuration}'';
          push = app "smithub-push" [ ] ''exec sh ${self}/scripts/install-push.sh "''${1:-${instance}}"'';
        });

      # The template's configuration as it is, built in CI-style checks.
      nixosConfigurations.example-aarch64 = lima "aarch64-linux";
      nixosConfigurations.example-x86_64 = lima "x86_64-linux";
    };
}
