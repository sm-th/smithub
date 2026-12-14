{
  # Your smithub VM. Edit vm.nix, then `nix run .#up` creates or updates the Lima VM "smithub"
  # from this directory. smithub in it reads the ActivityWatch of this Mac.
  inputs = {
    smithub.url = "github:sm-th/smithub";
    nixpkgs.follows = "smithub/nixpkgs";
    nixos-lima.follows = "smithub/nixos-lima";
  };

  outputs = { self, smithub, nixpkgs, nixos-lima, ... }: {
    nixosConfigurations.vm = nixpkgs.lib.nixosSystem {
      system = "aarch64-linux"; # x86_64-linux on an Intel Mac
      modules = [
        nixos-lima.nixosModules.lima
        smithub.nixosModules.lima-vm
        smithub.nixosModules.default
        ./vm.nix
      ];
    };

    apps = smithub.lib.vmApps { config = self; };
  };
}
