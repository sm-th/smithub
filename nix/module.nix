# services.smithub: an ActivityWatch replica that another machine fills through aw-sync, and
# `smithub sessions --finished` on a timer over it.
#
# The recording machine runs `aw-sync sync` and copies its sync folder into <dataDir>/sync (see
# scripts/push-activity.sh). Here, every `interval`, aw-sync imports that folder into the replica
# and smithub audits the sessions that have ended since the last run.
self:
{ config, lib, pkgs, ... }:

let
  cfg = config.services.smithub;
  system = pkgs.stdenv.hostPlatform.system;
  json = pkgs.formats.json { };
  configFile = json.generate "smithub.json" (lib.recursiveUpdate {
    activitywatch_url = "http://127.0.0.1:${toString cfg.port}/api/0";
    out_dir = "${cfg.dataDir}/out";
    gitleaks = lib.getExe pkgs.gitleaks;
  } cfg.settings);
  run = pkgs.writeShellScript "smithub-run" ''
    aw-sync --port ${toString cfg.port} --sync-dir ${cfg.dataDir}/sync sync \
      || echo "aw-sync failed; auditing the data imported before" >&2
    exec smithub --config ${configFile} sessions --finished
  '';
in
{
  options.services.smithub = {
    enable = lib.mkEnableOption "smithub over an ActivityWatch replica fed by aw-sync";

    package = lib.mkOption {
      type = lib.types.package;
      default = self.packages.${system}.smithub;
      description = "The smithub package.";
    };

    activitywatch = lib.mkOption {
      type = lib.types.package;
      default = self.packages.${system}.aw-server-rust;
      description = "aw-server-rust with aw-sync, 0.14 or newer to read the folder layout of `aw-sync sync`.";
    };

    user = lib.mkOption {
      type = lib.types.str;
      default = "smithub";
      description = ''
        Account that runs the services and owns dataDir. The recording machine copies its sync
        folder into dataDir/sync as this account.
      '';
    };

    createUser = lib.mkOption {
      type = lib.types.bool;
      default = true;
      description = "Create `user` as a system account; false when it exists already, e.g. a VM's login user.";
    };

    dataDir = lib.mkOption {
      type = lib.types.path;
      default = "/var/lib/smithub";
      description = "Holds sync/ (copied in by the recording machine), activitywatch/ (the replica) and out/ (smithub's results).";
    };

    port = lib.mkOption {
      type = lib.types.port;
      default = 5600;
      description = "Port of the replica, on 127.0.0.1 only.";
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

    systemd.tmpfiles.settings."10-smithub" = lib.genAttrs
      [ cfg.dataDir "${cfg.dataDir}/sync" "${cfg.dataDir}/activitywatch" "${cfg.dataDir}/out" ]
      (_: { d = { user = cfg.user; mode = "0700"; }; });

    systemd.services.smithub-activitywatch = {
      description = "ActivityWatch replica for smithub";
      wantedBy = [ "multi-user.target" ];
      after = [ "network.target" ];
      environment.HOME = cfg.dataDir;
      serviceConfig = {
        User = cfg.user;
        ExecStart = "${lib.getExe' cfg.activitywatch "aw-server"} --host 127.0.0.1 --port ${toString cfg.port}"
          + " --dbpath ${cfg.dataDir}/activitywatch/sqlite.db";
        Restart = "always";
        RestartSec = 5;
      };
    };

    systemd.services.smithub = {
      description = "Import synced activity and audit the sessions that have ended";
      requires = [ "smithub-activitywatch.service" ];
      after = [ "smithub-activitywatch.service" "network-online.target" ];
      wants = [ "network-online.target" ];
      environment.HOME = cfg.dataDir;
      path = [ cfg.package cfg.activitywatch ] ++ cfg.path;
      serviceConfig = {
        Type = "oneshot";
        User = cfg.user;
        ExecStart = run;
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
