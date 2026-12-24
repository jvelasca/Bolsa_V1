"""Frontera de ruta e identidad de línea de comandos."""

from __future__ import annotations

from bolsa_launcher.commands import (
    command_belongs_to_this_repo,
    command_has_absolute_run_dev_path,
    text_contains_repo_root,
)
from bolsa_launcher.paths import REPO_ROOT

ROOT = str(REPO_ROOT.resolve())


def test_repo_root_requires_directory_boundary() -> None:
    assert text_contains_repo_root(f"node {ROOT}\\scripts\\run-dev.mjs") is True
    sibling = f"{ROOT}_old"
    assert text_contains_repo_root(f"node {sibling}\\scripts\\run-dev.mjs") is False


def test_command_belongs_rejects_sibling_repo() -> None:
    sibling_cmd = f"node {ROOT}_old\\scripts\\run-dev.mjs"
    assert command_belongs_to_this_repo(sibling_cmd) is False
    assert command_belongs_to_this_repo(f"node {ROOT}\\scripts\\run-dev.mjs") is True


def test_absolute_run_dev_path_detects_windows_drive() -> None:
    assert command_has_absolute_run_dev_path(r"node C:\otra\copia\scripts\run-dev.mjs") is True
    assert command_has_absolute_run_dev_path("node scripts/run-dev.mjs") is False
