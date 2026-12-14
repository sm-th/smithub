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

  # The ActivityWatch of the Mac this VM runs on, on 127.0.0.1:5600 here as it is there. Lima
  # reaches the host as host.lima.internal, but ActivityWatch refuses requests whose Host header is
  # not localhost (its guard against DNS rebinding), so connections are forwarded at the TCP level
  # and clients keep sending Host: 127.0.0.1:5600. smithub's default URL then points at the Mac.
  systemd.sockets.activitywatch-host = {
    wantedBy = [ "sockets.target" ];
    listenStreams = [ "127.0.0.1:5600" ];
  };
  systemd.services.activitywatch-host = {
    description = "Forward 127.0.0.1:5600 to ActivityWatch on the Lima host";
    requires = [ "activitywatch-host.socket" ];
    after = [ "activitywatch-host.socket" "network-online.target" ];
    wants = [ "network-online.target" ];
    serviceConfig = {
      ExecStart = "${pkgs.systemd}/lib/systemd/systemd-socket-proxyd host.lima.internal:5600";
      DynamicUser = true;
    };
  };

  system.stateVersion = "26.05";
}
