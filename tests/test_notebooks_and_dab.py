from __future__ import annotations

import ast
import json
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]


def test_all_databricks_notebooks_parse_as_python() -> None:
    notebooks = sorted((ROOT / "notebooks").glob("*.py"))

    assert len(notebooks) == 4
    for path in notebooks:
        source = path.read_text(encoding="utf-8")
        without_magic_markdown = "\n".join(
            line for line in source.splitlines() if not line.startswith("# MAGIC")
        )
        tree = ast.parse(without_magic_markdown, filename=str(path))
        assert not any(
            isinstance(node, ast.Raise)
            and isinstance(node.exc, ast.Call)
            and isinstance(node.exc.func, ast.Name)
            and node.exc.func.id == "SystemExit"
            and node.exc.args
            and isinstance(node.exc.args[0], ast.Constant)
            and node.exc.args[0].value == 0
            for node in ast.walk(tree)
        ), path.name


def test_bundle_builds_wheel_with_direct_engine() -> None:
    config = yaml.safe_load((ROOT / "databricks.yml").read_text(encoding="utf-8"))

    assert config["bundle"]["engine"] == "direct"
    assert config["artifacts"]["kowhai_lakehouse"]["type"] == "whl"
    assert config["artifacts"]["kowhai_lakehouse"]["build"] == "uv build --wheel"


def test_dab_resource_definitions_and_genie_space_are_valid() -> None:
    resources = ROOT / "resources"
    jobs = yaml.safe_load((resources / "jobs.yml").read_text(encoding="utf-8"))["resources"][
        "jobs"
    ]
    pipelines = yaml.safe_load(
        (resources / "pipelines.yml").read_text(encoding="utf-8")
    )["resources"]["pipelines"]
    apps = yaml.safe_load((resources / "apps.yml").read_text(encoding="utf-8"))["resources"][
        "apps"
    ]
    genie_spaces = yaml.safe_load(
        (resources / "genie_spaces.yml").read_text(encoding="utf-8")
    )["resources"]["genie_spaces"]

    orchestrator = jobs["kowhai_e2e_orchestrator"]
    tasks = orchestrator["tasks"]
    assert len(tasks) == 4
    assert {task["task_key"] for task in tasks} == {
        "bootstrap_and_ingest",
        "run_coffee_medallion_pipeline",
        "apply_uc_governance_and_metrics",
        "verify_odcs_contracts_wheel",
    }
    assert pipelines["kowhai_coffee_medallion"]["serverless"] is True
    assert apps["kowhai_barista_cockpit"]["name"] == "kowhai-barista-cockpit"

    genie_config = genie_spaces["kowhai_coffee_genie"]
    genie_file = (resources / genie_config["file_path"]).resolve()
    genie_definition = json.loads(genie_file.read_text(encoding="utf-8"))
    assert isinstance(genie_definition, dict)


def test_governance_notebook_uses_packaged_sql_and_fails_loudly() -> None:
    text = (ROOT / "notebooks" / "03_apply_uc_governance_and_metrics.py").read_text(
        encoding="utf-8"
    )
    assert "from kowhai_lakehouse.sql_utils import" in text
    assert "load_governance_sql(catalog)" in text
    assert "def split_sql_batches" not in text
    assert "raise RuntimeError" in text
    assert "glob(" not in text


def test_bootstrap_notebook_leaves_governance_ddl_to_compiled_sql() -> None:
    text = (ROOT / "notebooks" / "02_bootstrap_and_ingest.py").read_text(encoding="utf-8")
    assert "CREATE TABLE" not in text
    assert "CREATE SCHEMA IF NOT EXISTS" in text
