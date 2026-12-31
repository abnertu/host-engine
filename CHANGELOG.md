# Changelog

## 0.11.0 (2026-12-31)

### Features

- **resources**: Take the engine of Forma
- **output**: Own the color decision and the result lines (breaking)
- Export the names that consumers already import
- **output**: Add the styles of a command and style each line apart
- **plan**: Print only the changes and the totals of a plan (breaking)
- **progress**: Take a look for the running row

### Fixes

- **toml**: Write only valid TOML
- **plan**: Write "1 change" in the summary of a plan with one change

### Performance

- Load rich only for a progress display
- Load the exported names of the package on first use

### Refactoring

- Rename the package to host_engine (breaking)
- **resources**: Take the owner of the records as an argument (breaking)
- **lock**: Take only a number as the timeout (breaking)
- **resources**: Annotate the fake host
- **system**: Remove three helpers without a caller

### Documentation

- Describe host-engine and its rules
- State the contract of each public name in its docstring
- **reference**: Generate signatures, members and fields
- Rewrite the guides around the generated reference
- **agents**: Give three sections the reason that their rules share
- Use one description and common words
- **readme**: Replace the demo GIF with a session that a test runs
- Describe the package as the README does
- **readme**: Show the mascot of host-engine

## 0.10.2 (2026-12-31)

### Performance

- **files**: Check a path with one lstat for each component

### Documentation

- **readme**: Write the example file without a pending marker
- **demo**: Add a recorder for the README GIF
- **readme**: Show the adapter contract in a GIF and move the API to docs/api.md
- **readme**: Drop the recorder link and the method from the demo caption
- Generate the API reference from the docstrings

## 0.10.1 (2026-12-07)

### Fixes

- **tests**: Pass the build on a loaded builder

## 0.10.0 (2026-11-27)

### Features

- **files**: Read and write bytes and symlinks

## 0.9.0 (2026-11-13)

### Features

- **system**: Remove a declared subordinate range

### Refactoring

- **system**: Parse timedatectl output with the systemctl parser

## 0.8.0 (2026-11-07)

### Features

- **system**: Expose read-only subordinate range inspection

### Fixes

- **testing**: Align fake native calls with the runtime contract (breaking)
- **system**: Validate native subordinate ID records

## 0.7.0 (2026-11-05)

### Features

- Redact configured secrets from native diagnostics

### Refactoring

- Move consumer paths and markers out of the library (breaking)
- Type the adapter protocol and pass the invocation context (breaking)
- Name the source, line and key in every conflict (breaking)
- Document every public symbol and use one name for the runner (breaking)

### Documentation

- Rewrite the README and agent rules to the repo-docs template

Earlier history is in `git log`.
