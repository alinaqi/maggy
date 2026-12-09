"""The package, the distribution metadata and the API all report one version."""

from __future__ import annotations

import tomllib
from pathlib import Path

import maggy
from maggy.main import create_app

PYPROJECT = Path(__file__).resolve().parents[1] / "pyproject.toml"


def test_package_version_matches_pyproject() -> None:
    project = tomllib.loads(PYPROJECT.read_text())["project"]
    assert maggy.__version__ == project["version"]


def test_api_reports_the_package_version(mock_cfg, monkeypatch) -> None:
    monkeypatch.setattr("maggy.config.load_or_bootstrap", lambda: mock_cfg)
    assert create_app().version == maggy.__version__
