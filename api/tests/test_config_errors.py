"""A list setting that is not JSON stops the API with one readable line."""

import os
import subprocess
import sys
from pathlib import Path

import pytest

API_DIR = Path(__file__).parent.parent


def _import_config(**env):
    return subprocess.run(
        [sys.executable, "-c", "import config; print(config.settings.allowed_hosts)"],
        cwd=API_DIR,
        env={**os.environ, **env},
        capture_output=True,
        text=True,
        timeout=60,
    )


@pytest.mark.parametrize("name", ["ALLOWED_HOSTS", "CORS_ORIGINS"])
def test_a_plain_value_names_the_setting_and_the_right_form(name):
    result = _import_config(**{f"CLAUDE_KARMA_{name}": "karma.lan"})
    assert result.returncode == 1
    assert "Traceback" not in result.stderr
    assert name.lower() in result.stderr
    assert """CLAUDE_KARMA_ALLOWED_HOSTS='["karma.lan"]'""" in result.stderr


def test_a_json_array_loads():
    result = _import_config(CLAUDE_KARMA_ALLOWED_HOSTS='["karma.lan"]')
    assert result.stdout.strip() == "['karma.lan']"
