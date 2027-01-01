# AGENTS Instructions

host-engine is a generic Python library that makes a Linux host match a manifest that Nix evaluated. Its consumers run it as root on live hosts.

## Scope

- Build only the parts that the user named. A part is a command, an option, a package, a tool or a guide.
- Write each part that a review finding or your own idea asks for as a question to the user. Do not build it. A project otherwise grows beyond its purpose.

## Ownership

The library does the mechanics, and the adapter that uses it owns all policy. An adapter passes in each path and name of its own, so the library writes state only where an adapter put it.

- Keep the library generic. Feature policy belongs to the adapter that uses it, for example the desired state of a hotspot or a firewall.
- Keep feature names and project names out of the library. The input of `resources` states results, never steps, conditions or commands.
- Take each host path, marker name, drop-in name and lock path as a required argument. Give it no default. A missing argument then fails loudly. A default would silently write state at a new location.
- `resources` is the exception for the paths that each Linux host with systemd and Nix has:
  - `/etc` for an `environment.etc` entry
  - `/etc/group`
  - `/usr/lib/systemd/system`
  - `/nix/store`
- `resources` also needs pacman, and it knows the receipt name `core`. That adapter has no marker prefix.
- Take each path and name of a project from its `Owner`.

## Secrets

- Never read or print the adopted originals, the environment-style files or the credentials of a live host.
- Keep them out of Git, command arguments, logs and error messages.
- Use fake values in tests and fixtures.
- Send command output through `Native` redaction.
- Never copy an adopted original outside `adopted/` of the state directory. It can hold secrets.

## Library contracts

Each consumer locks a commit of `main`, so no version range protects it from a change. The exports and the error text are what the consumers and their operators depend on.

- Keep the runtime dependencies to the standard library and `rich`.
- Name the path, unit, command or key in each error.
- Removing or renaming an export is a breaking change. Mark its commit as breaking.
- Before 1.0.0, keep no compatibility and write no migration guide.
- Adapt each consumer to a breaking commit before its lock moves.

## Resources

A run can stop at each step, and the next run must be able to continue or to undo. A withdrawal removes what the declaration no longer holds and restores the earlier state. The host also holds files that no adapter wrote, and those belong to its operator.

- Record the intent and the record before the native change. Clear the intent after success. A crash in between then leaves a record that withdrawal can revert.
- Stop at a withdrawn file that changed since the owner wrote it. An operator edit is then never lost.
- A receipt key and each path below `Owner.state` are a contract with deployed hosts. A change of one is a breaking change, and each consumer adapts to it.
- Leave unchanged files and healthy units alone.

## Output

- Print through `output`, or through `result` and `converged` of `BaseAdapter`. Each consumer then prints the same lines.
- Decide color only in `output.decorated`.

## Git

- Write commits in [Conventional Commits 1.0.0](https://www.conventionalcommits.org/en/v1.0.0/) format.
- Start the type, the scope and the description in lowercase. Keep the case of code identifiers and proper nouns.
- For a non-trivial change, write a commit body that explains why.
- Mark a breaking change with `!` and a `BREAKING CHANGE:` footer.
- Author commits as the user alone. Add no agent trailers or links, such as `Co-Authored-By` or a session URL.
- Commit as the plan progresses.
- Before you push, squash related commits into one commit to keep the history clean.
- Push only after the user approves that push. A push is public and starts pipelines.

## Releases

- Version releases with [Semantic Versioning 2.0.0](https://semver.org/). In 0.x, a breaking change raises the minor version.
- Name each release tag `vX.Y.Z`.
- Raise the version when a plan is complete or a change is breaking. Then write the changelog and tag the commit, as [docs/releases.md](docs/releases.md) describes.
- Start `publish-release.yml` by hand only when the user asks for a release.
- Never move a pushed tag. A lock file of a consumer can still name it.

## Tests

- Add a test to the repo only when it guards behavior that no existing test covers.
- The test must fail when that behavior breaks. Weigh this before you add each test. A test that cannot fail hides the break that it claims to guard.
- Run throwaway tests freely to check your work.
- Keep throwaway tests out of the repo unless they meet the bar above.
- Test subprocess diagnostics with `Native` and a patched `subprocess.run`.
- Use `resources.testing` in a consumer test that needs a fake host. A second fake would drift from the engine.

## Validation

- Load the `code-quality` skill before you change code.
- Prove a result on the program that the user runs, in its version. A test with another copy can pass while the program of the user fails.
- Validate with `nix flake check`. It runs the unit tests, pyright strict, and the formatter and linter of each language.
- Format the files with `nix develop -c just fmt`. It also applies the safe lint fixes.
- Run `nix develop -c just reference` after you change a public name, its signature or its docstring. `nix flake check` fails while `docs/reference/` is stale.
- `python -m unittest` in the dev shell tests the installed store copy, not the working tree.
- Flakes see tracked files only. Stage each new file with `git add` before a Nix command.

## CI

- Keep a CI check only when it catches a concrete failure that no existing check covers.
- Identify that failure before you add or keep the check.
- Apply the test rules to CI checks too.
- Run the repo's entry points against real inputs or isolated fixtures.
- Reject duplicate checks, source-text assertions, copied inventories and checks that only prove that a command or file exists. Such a check adds run time and catches no failure.
- Propagate command failures.
- Count a missing prerequisite or skipped required coverage as a failure. A skipped check otherwise reports success.
- After you change these rules, audit the repo against them.
- Validate changes locally. Then verify the required CI on the pushed commit. The CI environment differs from the local one.
- Set a time limit for each job, such as `timeout-minutes` or `timeout`. A hung job otherwise holds a runner until the host limit.
- Report each uncovered contract and each unavailable check.
- Name CI files in kebab-case by purpose, such as `deploy-production.yml`.
- Keep reserved host filenames, including `.gitlab-ci.yml`.
- Name workflows in Title Case, such as `Deploy Production`.
- Keep the repository name out of workflow names.
- Name the workflow that validates the whole repository by its action alone, such as `Validate`.
- Name job IDs in snake_case, such as `build_image`.
- Preserve proper nouns and code identifiers when applying case.
- Prefer a specific purpose, such as `deploy-production.yml`, over a vague name, such as `production.yml`.
- Omit redundant host or artifact words, as in `github-action-build.yml` and `build-workflow.yml`.
- Name each workflow, job and step by its target and action.
- Keep job display names unique within the repository. Required checks select a job by its name.
- Update dispatch references, dependencies, release gates, required check contexts and badges together when renaming CI artifacts.
- Run the checks in branch and pull request pipelines, never in tag pipelines. A tag pipeline builds and smoke-tests any package, publishes it, and then creates the release. The branch pipeline already checked the tagged commit.
- Protect the release tags. Only protected refs can read the release credentials.
- Start each release job with a check that the tagged commit is on the default branch. A tag can point at a commit that no branch pipeline checked.
- Match release jobs to the tag format of the version, such as `/^[0-9]+\.[0-9]+\.[0-9]+(-[0-9A-Za-z.-]+)?$/`.
- A tag pipeline uses the CI config of the tagged commit. Merge a CI change to the default branch before you tag.
- Run the checks in a workflow on `pull_request` and on `push` to branches.
- In a workflow with a `paths` filter, include each local action and each reusable workflow that the workflow uses. A change to one of them then starts the workflow.
- Start each GitHub step name with a verb, such as `Install Dependencies` or `Run Tests`.
- Run the release in a separate workflow.
- Check out release jobs with `fetch-depth: 0`, so that the ancestry check sees the default branch.

## Docs

- Keep each doc concise and plain. Each sentence must carry information.
- Write only general rules in `AGENTS.md`. A general rule changes how an agent does later, unrelated tasks.
- Record a fact about one place or one failure at its source: a code comment, a test, a commit body, an ADR or an issue.
- Generate a reference for options, commands and an API from the code. Write Markdown by hand only for content that no declaration holds. A hand-copied table goes stale.
- Give the reason of a rule in the same list item, when an agent cannot derive it. The reason decides the cases that the rule does not name.
- Start a section of rules with a lead paragraph only when its rules share one reason or one principle. State it in one to three descriptions.
- Write no instruction in a lead. Write each rule as a list item, one rule for each item.
- A lead must decide a case that no item names. Delete a lead for which you can name no such case.
- State only what a reader can check in the code, a test, a measurement or a source. Describe a planned feature as planned.
- Leave out praise words, such as `powerful` or `seamless`. Use `all`, `each` and `never` in a claim only when the code enforces it.
- Use the word that a developer with English as a second language knows. Explain a term of the project once, at its first use.
- Write English docs in US English. Follow these rules of [ASD-STE100](https://www.asd-ste100.org/), but not its dictionary:
  - Give one instruction in each sentence.
  - Write instructions in the imperative and in the active voice.
  - Use one word for one meaning, and one meaning for one word.
  - An instruction has 20 words or fewer. A description has 25 words or fewer.
- Review each sentence over these limits. Split it if it holds more than one instruction or fact.
- Use a numbered list for three or more instructions in a fixed order, also across sentences.
- Write a set of full-sentence items, or of more than five items, as a bullet list. Otherwise, the set can stay in one sentence, even when the sentence is over the limits.
- Write a non-English doc in two passes:
  1. Write an English draft to these rules.
  2. Translate the draft:
     1. Keep its sentence boundaries and one term for each concept.
     2. Keep commands, paths and code unchanged.
     3. Use the natural word order of the target language.
- State in the docstring of each public name what it does, what it returns, which errors it raises and its limits. Do not repeat the signature.
- Describe the fields of a class, its constructor parameters and its attributes as a list in the class docstring. The generator cannot read a comment.
- Read [docs/concepts.md](docs/concepts.md) before you change errors, markers, receipts or the boundary to an adapter. It holds what several names share.
- Keep the Usage blocks of the README equal to `docs/assets/demo/motd.py`, `manifest.json` and their real output. `tests/test_readme_example.py` rejects a difference.
- Read [docs/releases.md](docs/releases.md) before you change the release workflow or its validation gate.
