# Contributing to mcp-a2a-lint

Thank you for your interest in contributing to **mcp-a2a-lint**!

## Development Setup

1. Clone the repository and create a virtual environment:
   ```bash
   git clone https://github.com/Afreed007/mcp-a2a-lint.git
   cd mcp-a2a-lint
   python -m venv .venv
   # Windows:
   .venv\Scripts\activate
   # Linux/macOS:
   source .venv/bin/activate
   ```

2. Install in editable mode with dev dependencies:
   ```bash
   pip install -e ".[dev]"
   ```

## Running Tests & Linter

Before opening a pull request, make sure all tests and lint checks pass:

```bash
pytest -v
ruff check src tests
```

## Guidelines

- Keep `mcp-a2a-lint` **lightweight and offline** (no heavy ML/GPU dependencies or network calls).
- Add unit tests and fixtures in `tests/` for any new lint rules, trace checks, or diff rules.
- Follow existing code style enforced by `ruff`.
