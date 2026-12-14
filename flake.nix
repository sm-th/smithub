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
      });

      # services.smithub: smithub on a timer over a running ActivityWatch.
      nixosModules.default = import ./nix/module.nix self;
      # The base system of a smithub VM in Lima (use together with nixos-lima's module): reads the
      # ActivityWatch of the Mac it runs on.
      nixosModules.lima-vm = ./nix/lima-vm.nix;

      # `nix flake init -t github:sm-th/smithub#vm`: your own VM configuration, kept wherever you like.
      templates.vm = {
        path = ./templates/vm;
        description = "A smithub VM in Lima: your configuration, applied with `nix run .#up`";
      };

      # Apps for a VM configuration flake: `up` creates or updates the Lima VM from it, with Lima
      # from nixpkgs so it does not depend on what is on PATH.
      lib.vmApps = { config, instance ? "smithub", configuration ? "vm" }: forAll (pkgs: {
        up = {
          type = "app";
          program = lib.getExe (pkgs.writeShellApplication {
            name = "smithub-vm-up";
            runtimeInputs = [ pkgs.lima ];
            text = ''exec sh ${self}/scripts/vm-up.sh ${instance} ${config} ${configuration}'';
          });
        };
      });

      # The template's configuration as it is, built in CI-style checks.
      nixosConfigurations.example-aarch64 = lima "aarch64-linux";
      nixosConfigurations.example-x86_64 = lima "x86_64-linux";
    };
}
