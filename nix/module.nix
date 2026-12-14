# services.smithub: `smithub sessions --finished` on a timer, reading a running ActivityWatch.
#
# In a Lima VM (nixosModules.lima-vm) that is the ActivityWatch of the Mac the VM runs on, forwarded
# to the VM's 127.0.0.1:5600: one copy of the data, nothing synced.
self:
{ config, lib, pkgs, ... }:

let
  cfg = config.services.smithub;
  system = pkgs.stdenv.hostPlatform.system;
  json = pkgs.formats.json { };
  configFile = json.generate "smithub.json" (lib.recursiveUpdate {
    activitywatch_url = cfg.activitywatchUrl;
    out_dir = "${cfg.dataDir}/out";
    gitleaks = lib.getExe pkgs.gitleaks;
  } cfg.settings);
in
{
  options.services.smithub = {
    enable = lib.mkEnableOption "smithub on a timer over a running ActivityWatch";

    package = lib.mkOption {
      type = lib.types.package;
      default = self.packages.${system}.smithub;
      description = "The smithub package.";
    };

    activitywatchUrl = lib.mkOption {
      type = lib.types.str;
      default = "http://127.0.0.1:5600/api/0";
      description = ''
        The ActivityWatch API to read. Its API has no authentication: whoever reaches it can also
        change and delete events, so run nothing here that you would not give that access.
      '';
    };

    user = lib.mkOption {
      type = lib.types.str;
      default = "smithub";
      description = "Account that runs smithub and owns dataDir.";
    };

    createUser = lib.mkOption {
      type = lib.types.bool;
      default = true;
      description = "Create `user` as a system account; false when it exists already, e.g. a VM's login user.";
    };

    dataDir = lib.mkOption {
      type = lib.types.path;
      default = "/var/lib/smithub";
      description = "Holds out/ (smithub's results), and files the configuration points to, like an API key.";
    };

    interval = lib.mkOption {
      type = lib.types.str;
      default = "1min";
      description = "Time between the end of one run and the start of the next (systemd time span).";
    };

    settings = lib.mkOption {
      type = json.type;
      default = { };
      description = ''
        smithub configuration, as in config.example.json. activitywatch_url, out_dir and gitleaks
        are set to match this module unless given here.
      '';
    };

    path = lib.mkOption {
      type = lib.types.listOf lib.types.package;
      default = [ ];
      description = "Extra programs on the PATH of smithub, for example what on_session runs.";
    };
  };

  config = lib.mkIf cfg.enable {
    users.users = lib.mkIf cfg.createUser {
      ${cfg.user} = {
        isSystemUser = true;
        group = cfg.user;
        home = cfg.dataDir;
      };
    };
    users.groups = lib.mkIf cfg.createUser { ${cfg.user} = { }; };

    systemd.tmpfiles.settings."10-smithub" = lib.genAttrs [ cfg.dataDir "${cfg.dataDir}/out" ]
      (_: { d = { user = cfg.user; mode = "0700"; }; });

    systemd.services.smithub = {
      description = "Audit the work sessions that have ended";
      after = [ "network-online.target" ];
      wants = [ "network-online.target" ];
      environment.HOME = cfg.dataDir;
      path = [ cfg.package ] ++ cfg.path;
      serviceConfig = {
        Type = "oneshot";
        User = cfg.user;
        ExecStart = "${lib.getExe cfg.package} --config ${configFile} sessions --finished";
      };
    };

    systemd.timers.smithub = {
      wantedBy = [ "timers.target" ];
      timerConfig = {
        OnBootSec = "2min";
        OnUnitInactiveSec = cfg.interval;
      };
    };
  };
}
