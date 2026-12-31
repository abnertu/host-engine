{
  description = "Typed Python library that makes a Linux host match a JSON manifest. It lists each change first, and can undo what you remove from the manifest.";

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
          host-engine = pkgs.python3Packages.buildPythonPackage {
            pname = "host-engine";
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
          adapterPython = pkgs.python3.withPackages (_: [ host-engine ]);
        in
        {
          inherit host-engine adapterPython;
          default = host-engine;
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
            pkgs.runCommand "host-engine-source-format"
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
            pkgs.runCommand "host-engine-source-lint"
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
                # The README shows this file as it is, and tests/test_readme_example.py compares the two.
                jq empty docs/assets/demo/manifest.json
                touch "$out"
              '';

          docs-reference =
            pkgs.runCommand "host-engine-docs-reference"
              {
                nativeBuildInputs = [ python ];
              }
              ''
                cd ${./.}
                python -B scripts/generate_reference.py --check
                touch "$out"
              '';

          python-types =
            pkgs.runCommand "host-engine-python-types"
              {
                nativeBuildInputs = [ pkgs.pyright ];
              }
              ''
                cd ${./.}
                pyright --pythonpath ${python}/bin/python
                touch "$out"
              '';
        }
        // nixpkgs.lib.optionalAttrs pkgs.stdenv.hostPlatform.isLinux {
          # The interruption tests repeat a deployment for each point where it can stop.
          # Together they call fsync about 100,000 times. On a busy disk that takes 20
          # minutes, so their temporary roots stay in memory. The package build does not
          # run them, because each consumer builds the package.
          resources-tests =
            pkgs.runCommand "host-engine-resources-tests"
              {
                nativeBuildInputs = [ python ];
              }
              ''
                export TMPDIR=/dev/shm
                for test in ${./tests/resources}/test_*.py; do
                  python "$test"
                done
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
