{
  inputs = {
    flake-utils.url = "github:numtide/flake-utils";
    nix-update-scripts = {
      url = "github:jwillikers/nix-update-scripts";
      inputs = {
        flake-utils.follows = "flake-utils";
        nixpkgs.follows = "nixpkgs";
        pre-commit-hooks.follows = "pre-commit-hooks";
        treefmt-nix.follows = "treefmt-nix";
      };
    };
    nixpkgs.url = "github:NixOS/nixpkgs/nixos-26.11";
    pre-commit-hooks = {
      url = "github:cachix/pre-commit-hooks.nix";
      inputs = {
        nixpkgs.follows = "nixpkgs";
      };
    };
    treefmt-nix = {
      url = "github:numtide/treefmt-nix";
      inputs.nixpkgs.follows = "nixpkgs";
    };
  };
  outputs =
    {
      # deadnix: skip
      self,
      nix-update-scripts,
      nixpkgs,
      flake-utils,
      pre-commit-hooks,
      treefmt-nix,
    }:
    let
      overlays = import ./overlays { };
      overlaysList = with overlays; [
        chapterz
        chapterz-narrators
      ];
    in
    flake-utils.lib.eachDefaultSystem (
      system:
      let
        pkgs = import nixpkgs {
          inherit system;
          overlays = overlaysList;
        };
        pre-commit = pre-commit-hooks.lib.${system}.run (
          import ./pre-commit-hooks.nix { inherit pkgs treefmtEval; }
        );
        treefmtEval = treefmt-nix.lib.evalModule pkgs ./treefmt.nix;
      in
      {
        apps = {
          inherit (nix-update-scripts.apps.${system}) update-nix-direnv update-nixos-release;
          chapterz = {
            type = "app";
            program = pkgs.lib.getExe pkgs.chapterz;
            meta.description = "Print the chapters for an audiobook";
          };
          chapterz-narrators = {
            type = "app";
            program = pkgs.lib.getExe pkgs.chapterz-narrators;
            meta.description = "Find which audiobook tracks each narrator or guest voice appears on";
          };
          default = self.apps.${system}.chapterz;
        };
        checks = {
          inherit (pkgs) chapterz chapterz-narrators;
        };
        devShells.default = pkgs.mkShellNoCC {
          inherit (pre-commit) shellHook;
          nativeBuildInputs =
            with pkgs;
            [
              asciidoctor
              fish
              just
              lychee
              nushell
              treefmtEval.config.build.wrapper
            ]
            # Make formatters available for IDE's.
            ++ builtins.attrValues treefmtEval.config.build.programs
            ++ pre-commit.enabledPackages;
          inputsFrom = with pkgs; [
            chapterz
          ];
        };
        formatter = treefmtEval.config.build.wrapper;
        packages = {
          inherit (pkgs) chapterz chapterz-narrators;
          default = pkgs.chapterz;
        };
      }
    )
    // {
      overlays = overlays // {
        default = overlays.chapterz;
      };
    };
}
