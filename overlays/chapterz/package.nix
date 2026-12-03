{
  ffmpeg,
  lib,
  makeWrapper,
  nushell,
  stdenvNoCC,
  tone,
  whisper-cpp,
}:
if lib.versionOlder nushell.version "0.99" then
  throw "chapterz is not available for Nushell ${nushell.version}"
else
  stdenvNoCC.mkDerivation {
    pname = "chapterz";
    version = "0.1.0";

    src = ./../..;

    nativeBuildInputs = [ makeWrapper ];

    doCheck = true;

    buildInputs = [
      nushell
      tone
    ];

    checkPhase = ''
      runHook preCheck
      nu chapterz-tests.nu
      runHook postCheck
    '';

    installPhase = ''
      runHook preInstall
      # Keep the scripts out of bin so that they import each other rather than the Bash wrappers.
      install -D --mode=0755 --target-directory=$out/libexec/chapterz chapterz.nu embed-chapterz.nu transcribe-chapter-starts.nu
      runHook postInstall
    '';

    postFixup = ''
      for f in chapterz.nu embed-chapterz.nu ; do
        makeWrapper $out/libexec/chapterz/$f $out/bin/$f \
          --prefix PATH : ${
            lib.makeBinPath [
              tone
            ]
          }
      done
      makeWrapper $out/libexec/chapterz/transcribe-chapter-starts.nu $out/bin/transcribe-chapter-starts.nu \
        --prefix PATH : ${
          lib.makeBinPath [
            ffmpeg
            tone
            whisper-cpp
          ]
        }
    '';

    doInstallCheck = true;

    installCheckPhase = ''
      runHook preInstallCheck
      for f in $out/bin/*.nu ; do
        $f --help > /dev/null
      done
      runHook postInstallCheck
    '';

    meta = {
      description = "A script to help with creating audiobook chapters for MusicBrainz";
      homepage = "https://github.com/jwillikers/chapterz";
      # changelog = "https://github.com/jwillikers/chapterz/releases/tag/v${version}";
      license = with lib.licenses; [ mit ];
      # platforms = lib.platforms.linux;
      maintainers = with lib.maintainers; [ jwillikers ];
      mainProgram = "chapterz.nu";
    };
  }
