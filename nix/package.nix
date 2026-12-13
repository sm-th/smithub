{ lib, python3Packages }:

python3Packages.buildPythonApplication {
  pname = "smithub";
  version = "0.1.0";
  pyproject = true;
  src = lib.fileset.toSource {
    root = ../.;
    fileset = lib.fileset.unions [ ../pyproject.toml ../README.md ../LICENSE ../smithub ../tests ];
  };
  build-system = [ python3Packages.setuptools ];
  pythonImportsCheck = [ "smithub" ];
  checkPhase = ''
    runHook preCheck
    python -m unittest discover -s tests -t .
    runHook postCheck
  '';
  meta = {
    description = "An audit of what you did in each work session, from ActivityWatch data";
    homepage = "https://smithub.xyz";
    license = lib.licenses.asl20;
    mainProgram = "smithub";
  };
}
