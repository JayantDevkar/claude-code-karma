"""Tests for the settings drift monitor (scripts/check_schema_drift.py)."""

import importlib.util
import json
from pathlib import Path

import pytest

_SCRIPT = Path(__file__).resolve().parents[1] / "check_schema_drift.py"
_spec = importlib.util.spec_from_file_location("check_schema_drift", _SCRIPT)
drift = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(drift)

WATCHED = {
    "keys": ["permissions", "model"],
    "reference_only": ["permissions.defaultMode"],
}


def live_schema() -> dict:
    properties = {f"other{i}": {"type": "string"} for i in range(60)}
    properties["model"] = {"type": "string"}
    properties["permissions"] = {
        "type": "object",
        "additionalProperties": False,
        "properties": {"allow": {"items": {"$ref": "#/$defs/rule"}}},
    }
    return {
        "additionalProperties": True,
        "properties": properties,
        "$defs": {
            "rule": {"$ref": "#/$defs/ruleText"},
            "ruleText": {"type": "string"},
            "unused": {"type": "number"},
        },
    }


def live_reference(mode_default="Auto", link="/docs/en/model") -> str:
    others = "\n".join(f"### `other{i}`\n\nText.\n" for i in range(60))
    return f"""export const Chrome = () => <div/>

## All settings

| Key       | Description               | Topic | Scope |
| :-------- | :------------------------ | :---- | :---- |
| [`model`](#model) | Change the [model]({link}) | Model | Any |

{others}
### `model`

Set the [model]({link}) to use.

```bash
### `other0` in a code block is not a heading
```

### `permissions`

Rules.

### `permissions.defaultMode`

Default: {mode_default}.

## Next topic
"""


@pytest.fixture
def run(tmp_path):
    """Run the script on given live sources, against snapshots in a temp dir."""
    (tmp_path / "watched-keys.json").write_text(json.dumps(WATCHED))
    (tmp_path / "claude-code-settings.schema.json").write_text("{}")
    (tmp_path / "settings-reference.md").write_text("")

    def _run(schema=None, reference=None, *flags):
        (tmp_path / "live.json").write_text(json.dumps(schema or live_schema()))
        (tmp_path / "live.md").write_text(reference or live_reference())
        report = tmp_path / "report.md"
        if report.exists():
            report.unlink()
        args = ["--schema-dir", tmp_path, "--schema", tmp_path / "live.json"]
        args += ["--reference", tmp_path / "live.md", "--report", report, *flags]
        assert drift.main([str(a) for a in args]) == 0
        return report.read_text() if report.exists() else None

    _run(None, None, "--update")
    _run.dir = tmp_path
    return _run


def test_update_leaves_nothing_to_report(run):
    assert run() is None


def test_snapshot_holds_only_watched_keys_and_the_defs_they_reach(run):
    snapshot = json.loads((run.dir / "claude-code-settings.schema.json").read_text())
    assert set(snapshot["properties"]) == {"permissions", "model"}
    assert set(snapshot["$defs"]) == {"rule", "ruleText"}
    reference = (run.dir / "settings-reference.md").read_text()
    assert "### `other1`" not in reference
    assert "in a code block is not a heading" in reference
    assert "Next topic" not in reference


def test_moved_links_and_table_padding_are_not_drift(run):
    moved = live_reference(link="https://code.claude.com/docs/en/model.md")
    assert run(reference=moved.replace("| :-------- |", "| :- |")) is None


def test_unwatched_setting_is_not_drift(run):
    schema = live_schema()
    schema["properties"]["other1"] = {"type": "number"}
    assert run(schema=schema) is None


def test_new_nested_key_is_named_in_the_report(run):
    schema = live_schema()
    schema["properties"]["permissions"]["properties"]["blockWrites"] = {
        "type": "boolean"
    }
    report = run(schema=schema)
    assert report.startswith(drift.ISSUE_MARKER)
    assert "- `permissions`: added `permissions.blockWrites`" in report


def test_a_changed_default_in_the_docs_alone_is_drift(run):
    report = run(reference=live_reference(mode_default="Plan"))
    assert "+Default: Plan." in report
    assert "Changed definitions" not in report


def test_fingerprint_follows_the_live_content(run):
    def fingerprint(mode):
        report = run(reference=live_reference(mode_default=mode))
        return report.split("fingerprint:")[1].split(" ")[0]

    assert fingerprint("Plan") == fingerprint("Plan") != fingerprint("Manual")


@pytest.mark.parametrize("bad", ["schema", "reference"])
def test_a_bad_fetch_is_refused_and_changes_nothing(run, bad):
    names = ["claude-code-settings.schema.json", "settings-reference.md"]
    before = [(run.dir / name).read_text() for name in names]
    schema = {"properties": {"model": {}}} if bad == "schema" else None
    reference = "<html>blocked</html>" if bad == "reference" else None
    with pytest.raises(ValueError, match="bad fetch"):
        run(schema, reference, "--update")
    assert [(run.dir / name).read_text() for name in names] == before


def test_a_huge_diff_still_fits_in_an_issue(run):
    report = run(reference=live_reference(mode_default="x\n" * 60_000))
    assert len(report) < 65_536
    assert "cut off" in report


def test_the_real_snapshots_cover_every_watched_key():
    watched = json.loads(
        (drift.SCHEMA_DIR / "watched-keys.json").read_text(encoding="utf-8")
    )
    reference = (drift.SCHEMA_DIR / "settings-reference.md").read_text(encoding="utf-8")
    for key in watched["keys"] + watched["reference_only"]:
        assert f"### `{key}`" in reference, key
