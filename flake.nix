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
      systems = [ "aarch64-linux" "x86_64-linux" "aarch64-darwin" "x86_64-darwin" ];
      forAll = f: nixpkgs.lib.genAttrs systems (system: f nixpkgs.legacyPackages.${system});
      lima = system: nixpkgs.lib.nixosSystem {
        inherit system;
        modules = [
          nixos-lima.nixosModules.lima
          self.nixosModules.lima-vm
          self.nixosModules.default
          ./nix/example.nix
        ];
      };
    in
    {
      packages = forAll (pkgs: {
        default = self.packages.${pkgs.stdenv.hostPlatform.system}.smithub;
        smithub = pkgs.callPackage ./nix/package.nix { };
      } // nixpkgs.lib.optionalAttrs pkgs.stdenv.hostPlatform.isLinux {
        aw-server-rust = pkgs.callPackage ./nix/aw-server-rust.nix { };
      });

      # services.smithub: an ActivityWatch replica fed by aw-sync, and smithub on a timer.
      nixosModules.default = import ./nix/module.nix self;
      # The base system of a NixOS guest in a Lima VM (use together with nixos-lima's module).
      nixosModules.lima-vm = ./nix/lima-vm.nix;

      # A complete example VM; copy nix/example.nix into your own flake to configure yours.
      nixosConfigurations.example-aarch64 = lima "aarch64-linux";
      nixosConfigurations.example-x86_64 = lima "x86_64-linux";
    };
}
