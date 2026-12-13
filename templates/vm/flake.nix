{
  # Your smithub VM. Edit vm.nix, then:
  #   nix run .#up     create or update the Lima VM "smithub" from this directory
  #   nix run .#push   push this Mac's ActivityWatch data into it every minute (-- --remove stops)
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
