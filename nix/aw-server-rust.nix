# aw-server-rust and aw-sync as shipped in ActivityWatch v0.14.3. nixpkgs has 0.13.2, whose
# aw-sync cannot pull the {hostname}/{device_id} folder layout that `aw-sync sync` writes on 0.14.
{ aw-server-rust, fetchFromGitHub, rustPlatform }:

let
  # The aw-server-rust submodule commit in ActivityWatch v0.14.3.
  rev = "113752ddbf27fd323dc930907b67030c7a647413";
  src = fetchFromGitHub {
    owner = "ActivityWatch";
    repo = "aw-server-rust";
    inherit rev;
    hash = "sha256-kUF+LBYi6uLoMoVNTRUsE+IVPPzcuM3Az1TnC9Ei9s4=";
  };
in
aw-server-rust.overrideAttrs (old: {
  version = "0.14.3";
  inherit src;
  # nixpkgs' patch sets the version string of 0.13.2; it does not apply to this source.
  patches = [ ];
  cargoDeps = rustPlatform.fetchCargoVendor {
    inherit src;
    hash = "sha256-8qbH7jlduLQhfrGMbpvZYs/BMojzaGOIa3+Prv0tlO0=";
  };
  # Tests touch the network and the home directory; the 0.14.3 release already ran them.
  doCheck = false;
})
