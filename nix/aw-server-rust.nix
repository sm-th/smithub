# aw-server-rust and aw-sync as shipped in ActivityWatch v0.14.3. nixpkgs has 0.13.2, whose
# aw-sync cannot pull the {hostname}/{device_id} folder layout that `aw-sync sync` writes on 0.14.
{ aw-server-rust, fetchFromGitHub, makeWrapper, openssl, perl, pkg-config, rust-jemalloc-sys
, rustPlatform, sqlite }:

rustPlatform.buildRustPackage {
  pname = "aw-server-rust";
  version = "0.14.3";

  src = fetchFromGitHub {
    owner = "ActivityWatch";
    repo = "aw-server-rust";
    # The aw-server-rust submodule commit in ActivityWatch v0.14.3.
    rev = "113752ddbf27fd323dc930907b67030c7a647413";
    hash = "sha256-kUF+LBYi6uLoMoVNTRUsE+IVPPzcuM3Az1TnC9Ei9s4=";
  };
  cargoHash = "sha256-8qbH7jlduLQhfrGMbpvZYs/BMojzaGOIa3+Prv0tlO0=";

  # cargo-auditable runs `cargo metadata` with aw-sync's features applied to the whole workspace
  # and fails ("aw-client-rust does not have feature clap").
  auditable = false;

  nativeBuildInputs = [ makeWrapper pkg-config perl ];
  buildInputs = [ openssl rust-jemalloc-sys sqlite ];

  # The web UI nixpkgs builds for 0.13.2; the replica is read through the API, not browsed.
  env.AW_WEBUI_DIR = aw-server-rust.AW_WEBUI_DIR;

  # Tests touch the network and the home directory; the 0.14.3 release already ran them.
  doCheck = false;

  meta = aw-server-rust.meta // { mainProgram = "aw-server"; };
}
