# Coding Standards

This document defines the coding standards and conventions for the Arkēs project. All contributions should follow these rules.

## Python

- Use Ruff for formatting/linting, basedpyright for type checking.
- Type hints required on all function signatures and variables.
- Import order: standard library → third-party → local imports.
- Imports should always be alphabetically sorted within their group.
- Imports should always be merged, but each thing being imported should be on its own line followed by a comma. e.g.:
  ```python
  from typing import (
    Callable,
    cast,
  )
  ```
- Package `from .X import Y` lines should always come after `from X import Y` lines and be separated by a blank line
- Use `cast()` for type assertions when needed.
- Every `make/*.py` command must have exactly `register()` and `command()` functions.
- Use `[command] message` format for all command output to stderr.
- basedpyright warnings should also be addressed.
- Prefer early exits instead of if/else at the end of a statement.
- Try to reduce the levels on indentation in a method if possible. You can early exit, hoist common code, etc to accomplish this.
- Add a blank newline after any unindent. For example after unindenting from an if statement, the next line of code should have a newline between it and the if statement's body

## Go

- Use gofmt for formatting, go vet for static analysis
- Standard Go module structure in `tools/` directory

## Error Handling

- Use `sys.exit(1)` for command failures
- Print error messages to stderr
- Return boolean success/failure for internal functions
- Always check `is_root()` before attempting privileged operations

## Containerfile Conventions

- Always include dependency metadata:
  ```dockerfile
  # x-name=My Variant
  # x-depends=rootfs
  # x-templates=slim
  ```
- Standard build args: `HASH`