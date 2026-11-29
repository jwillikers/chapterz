_: {
  chapterz = _final: prev: {
    chapterz = prev.callPackage ./chapterz/package.nix { };
  };
  chapterz-narrators = _final: prev: {
    chapterz-narrators = prev.callPackage ./chapterz-narrators/package.nix { };
  };
}
