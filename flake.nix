{
  description = "Cross-platform native reconciliation adapter for Nix deployments";

  inputs = {
    nixpkgs.url = "github:NixOS/nixpkgs/nixos-26.05";
  };

  outputs =
    { self, nixpkgs }:
    let
      supportedSystems = [
        "x86_64-linux"
        "aarch64-linux"
        "x86_64-darwin"
        "aarch64-darwin"
      ];
      forAllSystems = nixpkgs.lib.genAttrs supportedSystems;
      # pyproject.toml holds the only version literal.
      inherit (builtins.fromTOML (builtins.readFile ./pyproject.toml)) project;

      # The checks and `just fmt` use the same tools.
      sourceTools = pkgs: [
        pkgs.actionlint
        pkgs.deadnix
        pkgs.jq
        pkgs.just
        pkgs.nixfmt
        pkgs.ruff
        pkgs.rumdl
        pkgs.shellcheck
        pkgs.statix
        pkgs.taplo
        pkgs.yamlfmt
        pkgs.yamllint
      ];
    in
    {
      packages = forAllSystems (
        system:
        let
          pkgs = nixpkgs.legacyPackages.${system};
          nix-adapter = pkgs.python3Packages.buildPythonPackage {
            pname = "nix-adapter";
            inherit (project) version;
            src = ./.;
            format = "pyproject";
            nativeBuildInputs = [ pkgs.python3Packages.flit-core ];
            nativeCheckInputs = [ pkgs.gitMinimal ];
            propagatedBuildInputs = [
              pkgs.python3Packages.rich
            ];
            checkPhase = ''
              python -m unittest discover -s tests
            '';
          };
          adapterPython = pkgs.python3.withPackages (_: [ nix-adapter ]);
        in
        {
          inherit nix-adapter adapterPython;
          default = nix-adapter;
        }
      );

      checks = forAllSystems (
        system:
        let
          pkgs = nixpkgs.legacyPackages.${system};
          python = self.packages.${system}.adapterPython;
        in
        {
          package = self.packages.${system}.default;

          source-format =
            pkgs.runCommand "nix-adapter-source-format"
              {
                nativeBuildInputs = sourceTools pkgs ++ [ pkgs.python3 ];
              }
              ''
                cd ${./.}
                ruff format --no-cache --check .
                python scripts/blank-lines.py docs scripts src tests
                nixfmt --check flake.nix
                rumdl fmt --no-cache --check .
                yamlfmt -lint .github .yamlfmt .yamllint.yml
                taplo fmt --check *.toml .taplo.toml
                just --unstable --fmt --check
                touch "$out"
              '';

          source-lint =
            pkgs.runCommand "nix-adapter-source-lint"
              {
                nativeBuildInputs = sourceTools pkgs;
              }
              ''
                cd ${./.}
                ruff check --no-cache .
                statix check .
                deadnix --fail flake.nix
                # This also checks each relative link and its anchor (MD057 and MD051).
                rumdl check --no-cache .
                yamllint --strict .github .yamlfmt .yamllint.yml
                actionlint .github/workflows/*.yml
                taplo lint *.toml .taplo.toml
                # The demo shows this file, so its layout stays as the README has it.
                jq empty docs/assets/demo/manifest.json
                touch "$out"
              '';

          docs-reference =
            pkgs.runCommand "nix-adapter-docs-reference"
              {
                nativeBuildInputs = [ python ];
              }
              ''
                cd ${./.}
                python -B scripts/generate_reference.py --check
                touch "$out"
              '';

          python-types =
            pkgs.runCommand "nix-adapter-python-types"
              {
                nativeBuildInputs = [ pkgs.pyright ];
              }
              ''
                cd ${./.}
                pyright --pythonpath ${python}/bin/python
                touch "$out"
              '';
        }
      );

      devShells = forAllSystems (
        system:
        let
          pkgs = nixpkgs.legacyPackages.${system};
        in
        {
          default = pkgs.mkShell {
            packages = sourceTools pkgs ++ [
              self.packages.${system}.adapterPython
              pkgs.python3Packages.flit-core
              pkgs.pyright
              pkgs.git-cliff
            ];
          };
        }
      );
    };
}
