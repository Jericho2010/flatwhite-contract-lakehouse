"""Kōwhai Coffee Co. "Flat White Lakehouse": LinkML-driven ODCS contracts for Databricks."""

from __future__ import annotations

from pathlib import Path

__version__ = "0.1.0"

__all__ = ["__version__", "compile_all", "resolve_project_root"]


def resolve_project_root(start: Path | None = None) -> Path:
    """Find the repo root (holding models/linkml) from this file, the cwd, or ``start``.

    Serverless-safe: works when ``__file__`` is undefined (Databricks notebooks/jobs).
    """
    origins: list[Path] = []
    if start is not None:
        origins.append(Path(start).resolve())
    if "__file__" in globals():
        origins.append(Path(__file__).resolve().parent)
    origins.append(Path.cwd().resolve())
    for origin in origins:
        for candidate in (origin, *origin.parents):
            if (candidate / "models" / "linkml").is_dir() or (
                candidate / "contracts" / "odcs"
            ).is_dir():
                return candidate
    return Path.cwd().resolve()


def compile_all(project_root: Path | None = None) -> dict[str, Path]:
    """Compile the LinkML domain model into ODCS contracts and generated artefacts."""
    from kowhai_lakehouse.compiler import compile_all as _compile_all

    return _compile_all(project_root)
