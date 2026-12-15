# Contributing to `fastapi-mvc-core`

Thank you for contributing to `fastapi-mvc-core`!

## Development Setup

1. Clone the repository and create a virtual environment:
   ```bash
   git clone <your-repo-url>
   cd fastapi-mvc-core
   python -m venv .venv
   source .venv/bin/activate  # Windows: .venv\Scripts\activate
   ```
2. Install the package in editable mode with development dependencies:
   ```bash
   pip install -e ".[dev]"
   ```
3. Run the test suite:
   ```bash
   pytest
   ```

## Coding Standards

- Keep `fastapi-mvc-core` completely **database-engine agnostic** (never hardcode `engine` or `DeclarativeBase` inside `src/fastapi_mvc_core/`).
- Use SQLAlchemy 2.0+ `Mapped` / `mapped_column` typing and async constructs (`select()`, `AsyncSession`), and ensure all relationships in tests/examples use `lazy="raise_on_sql"`.
- Document public APIs and update `docs/` whenever adding new hooks, mixins, or router options.
- Follow [Conventional Commits](https://www.conventionalcommits.org/) (`feat:`, `fix:`, `docs:`, `refactor:`, `test:`).
