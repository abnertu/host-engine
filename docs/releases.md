# Releases

Versions, the changelog and tags go on, but nothing is published for now. Each consumer locks a commit of `main`.

`pyproject.toml` holds the only version literal. The version rises when a plan is complete or a change is breaking.

1. Run `just release X.Y.Z`. It sets the version, prepends the git-cliff notes, commits and tags locally.
2. Push the release commit and its tag together:

   ```bash
   git push --atomic origin main vX.Y.Z
   ```

3. When the user asks for a release, start the release workflow for the tag:

   ```bash
   gh workflow run publish-release.yml -f tag=vX.Y.Z
   ```

A pushed tag starts no workflow. Never move a pushed tag.

## Validation gate

The release workflow publishes only a tag whose commit passed `validate-library.yml` on `main`.

- It waits up to 40 minutes for that run, and it requires the step that runs the flake checks.
- A failed run blocks the release. Run the validation again, then start the release workflow again for the same tag.
- The gate script comes from the branch that you start the workflow on. The checked commit comes from the tag.
- An older tag can have `check.yml` in place of `validate-library.yml`. The gate accepts both.
