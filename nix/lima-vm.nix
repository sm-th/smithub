# The base system of a NixOS guest in a Lima VM, after nixos-lima's sample configuration
# (https://github.com/nixos-lima/nixos-lima-config-sample). Import it together with
# nixos-lima's `nixosModules.lima`, which sets up the user and SSH access at boot.
{ lib, modulesPath, pkgs, ... }:

{
  imports = [ (modulesPath + "/profiles/qemu-guest.nix") ];

  services.lima.enable = true;
  # Lima creates its login user at boot.
  users.mutableUsers = true;
  services.openssh.enable = true;
  security.sudo.wheelNeedsPassword = false;

  nix.settings = {
    experimental-features = [ "nix-command" "flakes" ];
    trusted-users = [ "@wheel" ];
  };

  boot.loader.grub = {
    device = "nodev";
    efiSupport = true;
    efiInstallAsRemovable = true;
  };
  fileSystems."/boot" = {
    device = lib.mkForce "/dev/vda1";
    fsType = "vfat";
  };
  fileSystems."/" = {
    device = "/dev/disk/by-label/nixos";
    autoResize = true;
    fsType = "ext4";
    options = [ "noatime" "nodiratime" "discard" ];
  };

  environment.systemPackages = [ pkgs.gitMinimal ];

  # The ActivityWatch of the Mac this VM runs on: Lima forwards host.lima.internal to the host.
  services.smithub.activitywatchUrl = lib.mkDefault "http://host.lima.internal:5600/api/0";
  system.stateVersion = "26.05";
}
