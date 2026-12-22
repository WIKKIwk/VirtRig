"""Verification tests for cross-language (Go, Java, C#/.NET) thermal printing clients."""

from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
XLANG_ROOT = REPO_ROOT / "examples" / "cross_language"

HAS_PRINTING = importlib.util.find_spec("PIL") is not None and (
    importlib.util.find_spec("zxingcpp") is not None
)


def test_cross_language_client_sources_have_zero_external_dependencies() -> None:
    """Audit Go, Java, and C#/.NET clients for zero external deps and Apache-2.0 hygiene."""
    go_mod = (XLANG_ROOT / "printing_go" / "go.mod").read_text(encoding="utf-8")
    assert "require" not in go_mod
    go_src = (XLANG_ROOT / "printing_go" / "main.go").read_text(encoding="utf-8")
    assert "~HI" in go_src and "~HS" in go_src and "~JA~PS" in go_src

    java_src = (XLANG_ROOT / "printing_java" / "ThermalPrintingClient.java").read_text(
        encoding="utf-8"
    )
    assert "java.net.Socket" in java_src
    assert "~HI" in java_src and "~HS" in java_src and "~JA~PS" in java_src

    csproj = (XLANG_ROOT / "printing_dotnet" / "PrintingClient.csproj").read_text(encoding="utf-8")
    assert "PackageReference" not in csproj
    cs_src = (XLANG_ROOT / "printing_dotnet" / "Program.cs").read_text(encoding="utf-8")
    assert "TcpClient" in cs_src
    assert "~HI" in cs_src and "~HS" in cs_src and "~JA~PS" in cs_src

    readme = (XLANG_ROOT / "README.md").read_text(encoding="utf-8")
    assert "Issue `#32`" in readme
    assert "Apache-2.0" in readme


@pytest.mark.skipif(not HAS_PRINTING, reason="virtrig[printing] extras not installed")
async def test_cross_language_orchestrator_runs_available_toolchains() -> None:
    """Execute any installed Go/Java/.NET toolchains live; never fake missing toolchains."""
    from scripts.cross_lang_printing_interop import run_suite

    report = await run_suite(require_all=False, json_out=None)
    assert set(report["compiled_languages"]) | set(report["missing_toolchains"]) == {
        "go",
        "java",
        "dotnet",
    }
    for lang in report["compiled_languages"]:
        assert report["results"][lang]["status"] == "PASS"
        assert report["visual_parity"][lang] == {"zpl": 0.0, "tspl": 0.0, "escpos": 0.0}
