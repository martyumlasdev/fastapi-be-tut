# Ruff — Python Linting and Formatting

**Project:** FastAPI Tutorial  
**Category:** Development Tooling  
**Purpose:** Maintain code quality, consistency, and readability.

---

## 1. What is Ruff?

Ruff is a high-performance Python linter and formatter written in Rust.

It combines functionality traditionally handled by multiple Python development tools, including:

- Flake8 — code quality and linting.
- isort — import sorting.
- pyupgrade — modern Python syntax.
- autoflake — unused import and variable cleanup.
- Black — code formatting.

Ruff provides two primary capabilities:

| Capability | Purpose |
|---|---|
| Linting | Detects potential bugs, unused imports, problematic patterns, and code-quality issues. |
| Formatting | Automatically applies consistent formatting to Python code. |

**Important:** Linting and formatting are different operations. A file can pass linting but still need formatting.

## 2. Installation

We install Ruff as a development dependency using `uv`.

```bash
uv add --dev ruff
```

Why `--dev`?

Ruff is needed during development, not when the application runs in production.

The dependency is recorded in `pyproject.toml` and the lockfile.

## 3. Essential Commands

### Linting

Check a specific file:

```bash
uv run ruff check src/fastapi_tutorial/seed/seed.py
```

Check the entire source directory:

```bash
uv run ruff check src/
```

Automatically fix supported lint violations:

```bash
uv run ruff check --fix src/
```

Do not assume every reported problem can or should be fixed automatically. Review the findings first.

### Formatting

Format a specific file:

```bash
uv run ruff format src/fastapi_tutorial/seed/seed.py
```

Format the entire source directory:

```bash
uv run ruff format src/
```

Check formatting without modifying files:

```bash
uv run ruff format --check src/
```

### Watch mode

Run linting continuously as files change:

```bash
uv run ruff check --watch src/
```

This is useful during active development.

## 4. Understanding Ruff Rule Codes

Ruff uses rule identifiers to classify findings.

A rule usually consists of an alphabetical prefix and a number.

Examples:

| Rule | Meaning |
|---|---|
| F401 | Imported but unused |
| F841 | Local variable assigned but never used |
| E501 | Line too long |
| B008 | Function call in parameter default |
| I001 | Import block is unsorted |
| UP035 | Deprecated or outdated typing import |

The rule prefix identifies the originating rule family.

### Rule families

| Prefix | Origin / purpose |
|---|---|
| E | pycodestyle errors |
| F | Pyflakes |
| I | Import sorting |
| B | flake8-bugbear |
| UP | pyupgrade |
| RUF | Ruff-specific rules |

Ruff supports many additional rule families.

## 5. Understanding a Lint Error

Example:

```python
import os

def create_ticket():
    return "ticket"
```

Ruff may report:

```text
F401 `os` imported but unused
```

Interpretation:

- `F401`: Rule identifier.
- `os`: The unused import.
- The import is unnecessary because the code doesn't use it.

Fix:

```python
def create_ticket():
    return "ticket"
```

The objective isn't merely to silence Ruff. It's to understand why the code is being flagged.

## 6. Ruff Configuration

Ruff can be configured through `pyproject.toml`.

Example configuration for our FastAPI project:

```toml
[tool.ruff]
line-length = 88
target-version = "py313"

[tool.ruff.lint]
select = ["E", "F", "I", "B", "UP"]

[tool.ruff.lint.flake8-bugbear]
extend-immutable-calls = ["fastapi.Depends"]

[tool.ruff.format]
quote-style = "double"
indent-style = "space"
```

### Configuration explanation

**`line-length = 88`**

Sets the preferred maximum line length.

**`target-version = "py313"`**

Tells Ruff that the project targets Python 3.13.

**`select`**

Enables the selected rule families.

- E: Basic style errors.
- F: Python code errors and unused imports.
- I: Import sorting.
- B: Common bug patterns.
- UP: Modern Python syntax.

**`extend-immutable-calls`**

Tells Ruff that `fastapi.Depends` is an intentional callable in a parameter default.

This is relevant to FastAPI because dependency injection commonly uses:

```python
def get_current_user(
    db: Session = Depends(get_db),
):
    ...
```

Without the configuration, Ruff's B008 rule flags this pattern.

**`quote-style = "double"`**

Uses double quotes for strings when formatting.

**`indent-style = "space"`**

Uses spaces instead of tabs.

## 7. Understanding B008 and FastAPI

One of our actual findings was:

```text
B008 Do not perform function call `Depends`
in parameter defaults
```

Example:

```python
def get_current_user(
    db: Session = Depends(get_db),
):
    ...
```

Why does Ruff flag this?

In ordinary Python functions, function calls in default arguments are evaluated when the function is defined, not each time it is called.

FastAPI, however, deliberately uses `Depends()` in parameter declarations as part of its dependency injection system.

We don't want to rewrite valid FastAPI dependency declarations just to satisfy a general Python lint rule.

Instead, we configure Ruff:

```toml
[tool.ruff.lint.flake8-bugbear]
extend-immutable-calls = ["fastapi.Depends"]
```

This is a targeted configuration, not a blanket suppression of B008.

## 8. Ruff vs Python Compilation

These tools solve different problems.

| Tool | What it checks |
|---|---|
| `python -m py_compile` | Whether Python can compile the source file. |
| `ruff check` | Code-quality and lint violations. |
| `ruff format --check` | Whether formatting matches Ruff's formatter. |
| `ruff format` | Automatically formats the source code. |

Example workflow:

```bash
uv run python -m py_compile src/fastapi_tutorial/seed/seed.py

uv run ruff check src/

uv run ruff format --check src/
```

Passing all three provides useful validation, but does not prove that the application behaves correctly. Automated tests are still necessary.

## 9. Our Actual Experience

During Phase 7.3, we encountered several Ruff findings.

### B008 — FastAPI dependency declaration

We learned that framework conventions sometimes need targeted lint configuration.

### F401 — Unused import

We learned to distinguish genuinely unused imports from intentional package re-exports.

### Syntax errors in seed.py

Ruff detected a corrupted Python file containing duplicated and misplaced code.

We consolidated the file and preserved its database transaction handling:

```python
try:
    # Database operations
    db.commit()

except Exception:
    db.rollback()
    raise

finally:
    db.close()
```

This demonstrated that linting can reveal actual source-code problems, not just formatting preferences.

### Final verification

We successfully ran:

```bash
uv run python -m py_compile src/fastapi_tutorial/seed/seed.py

uv run ruff check src/fastapi_tutorial/seed/seed.py

uv run ruff format --check src/fastapi_tutorial/seed/seed.py

uv run ruff check src/
```

Final result:

**All checks passed.**

## 10. Recommended Development Workflow

For future development tasks:

1. Write or modify the code.
2. Run Ruff linting.
3. Review and understand reported violations.
4. Apply automatic fixes where appropriate.
5. Run Ruff formatting.
6. Run Python compilation when investigating syntax issues.
7. Execute relevant automated tests.
8. Review the Git diff before committing.

Useful commands:

```bash
# Lint
uv run ruff check src/

# Fix supported lint issues
uv run ruff check --fix src/

# Format
uv run ruff format src/

# Verify formatting
uv run ruff format --check src/

# Compile a specific Python file
uv run python -m py_compile path/to/file.py
```

---

## 11. Official Documentation

- Ruff documentation: https://docs.astral.sh/ruff/
- Linter: https://docs.astral.sh/ruff/linter/
- Formatter: https://docs.astral.sh/ruff/formatter/
- Configuration: https://docs.astral.sh/ruff/configuration/
- Rule reference: https://docs.astral.sh/ruff/rules/
- Settings reference: https://docs.astral.sh/ruff/settings/

## Key Takeaways

1. Ruff is both a linter and a formatter.
2. Linting identifies potential code-quality problems; formatting standardizes presentation.
3. Rule identifiers explain what Ruff detected.
4. Configuration should accommodate legitimate framework conventions without hiding real issues.
5. Automatic fixes should be reviewed rather than blindly trusted.
6. Passing Ruff checks does not replace automated testing.

**Our project standard:** Run Ruff throughout development, not just before deployment.