{
  ffmpeg,
  lib,
  python3Packages,
  tone,
  whisper-cpp,
}:
let
  # Not packaged in nixpkgs. The wheel is pure Python and bundles the VAD model.
  silero-vad = python3Packages.buildPythonPackage rec {
    pname = "silero-vad";
    version = "6.3";
    format = "wheel";
    src = python3Packages.fetchPypi {
      pname = "silero_vad";
      inherit version format;
      dist = "py3";
      python = "py3";
      hash = "sha256-SsOQNyq3luEwUWhPP2G7h+LuSe2UdiYoX01VoZ5qO5A=";
    };
    dependencies = with python3Packages; [
      packaging
      torch
    ];
    # torch propagates ninja, whose setup hook would replace the wheel's empty build phase.
    dontUseNinjaBuild = true;
    dontUseNinjaInstall = true;
    dontUseNinjaCheck = true;
    pythonImportsCheck = [ "silero_vad" ];
    meta = {
      description = "Pre-trained enterprise-grade voice activity detector";
      homepage = "https://github.com/snakers4/silero-vad";
      license = lib.licenses.mit;
    };
  };
in
python3Packages.buildPythonApplication {
  pname = "chapterz-narrators";
  version = "0.1.0";
  pyproject = true;

  src = ./../../narrators;

  build-system = with python3Packages; [ setuptools ];

  dependencies = with python3Packages; [
    numpy
    scikit-learn
    silero-vad
    soundfile
    speechbrain
    torch
  ];

  nativeCheckInputs = with python3Packages; [ pytestCheckHook ];

  pythonImportsCheck = [ "chapterz_narrators" ];

  makeWrapperArgs = [
    "--prefix PATH : ${
      lib.makeBinPath [
        ffmpeg
        tone
        whisper-cpp
      ]
    }"
  ];

  meta = {
    description = "Find which audiobook tracks each narrator or guest voice appears on";
    homepage = "https://github.com/jwillikers/chapterz";
    license = with lib.licenses; [ mit ];
    maintainers = with lib.maintainers; [ jwillikers ];
    mainProgram = "chapterz-narrators";
  };
}
