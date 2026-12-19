"""Smoke tests for the CLI."""

from __future__ import annotations

from typer.testing import CliRunner

from ai_workspace.cli import app

runner = CliRunner()


def test_cli_version():
    result = runner.invoke(app, ["version"])
    assert result.exit_code == 0
    assert "ai-workspace" in result.output


def test_cli_providers():
    result = runner.invoke(app, ["providers"])
    assert result.exit_code == 0
    assert "mock" in result.output


def test_cli_tools():
    result = runner.invoke(app, ["tools"])
    assert result.exit_code == 0
    assert "calculator" in result.output


def test_cli_ask_mock():
    result = runner.invoke(app, ["ask", "!calc 4 * 5"])
    assert result.exit_code == 0
    assert "20" in result.output


def test_cli_config():
    result = runner.invoke(app, ["config"])
    assert result.exit_code == 0
    assert "default_provider" in result.output
