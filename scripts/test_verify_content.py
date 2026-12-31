#!/usr/bin/env python3
"""Regression fixtures for scripts/verify_content.py and build_llms_txt.py."""

from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_llms_txt  # noqa: E402
from verify_content import (  # noqa: E402
    check_install_commands,
    check_landing_html,
    check_llms_prose,
    check_readme_prose,
    check_site_js,
)


def main() -> int:
    root = Path(__file__).resolve().parent.parent
    install_script = root / "scripts" / "install.sh"

    # Negative fixtures (must fail)
    errs = check_landing_html(
        '<main><p>EXIT=0, nproc=16, load avg 11.62. A seamless upgrade.</p></main>'
        '<script>var BENCH_DATA = { h: { note: "commit 8f0c8b3, median of 11 interleaved runs" } };</script>',
        "fixture.html",
    )
    assert any("PLACE-01" in e for e in errs), errs
    assert any("PLACE-02" in e for e in errs), errs
    assert any("META-01" in e for e in errs), errs
    assert any("SLOP-01" in e for e in errs), errs

    errs = check_site_js(
        'var BENCH_DATA = { d: { note: "commit deadbee, nproc=8, seamless speed", delta: "fast", sub: "median of 5 runs" } };'
        'var ARCH_INFO = { core: ["Core", "Runs on mutant checks"] };',
        "fixture.js",
    )
    assert any("PLACE-01" in e for e in errs), errs
    assert any("PLACE-02" in e for e in errs), errs
    assert any("META-01" in e for e in errs), errs
    assert any("SLOP-01" in e for e in errs), errs

    errs = check_llms_prose(
        "- Benchmarks (commit 8f0c8b3, Ryzen 7, 16 threads, powersave governor): leverage fast search.\n",
        "fixture-llms.txt",
    )
    assert any("PLACE-01" in e for e in errs), errs
    assert any("PLACE-02" in e for e in errs), errs
    assert any("SLOP-01" in e for e in errs), errs

    errs = check_readme_prose(
        "Measured on AMD Ryzen 7 (16 threads, powersave governor, median of 9 runs). Truly pivotal.",
        "fixture.md",
    )
    assert any("PLACE-02" in e for e in errs), errs
    assert any("SLOP-01" in e for e in errs), errs

    errs = check_readme_prose(
        "Verified with 4 TLA+ specs, 5 mutants, and 386 production files.",
        "fixture.md",
    )
    assert any("INV-01" in e for e in errs), errs

    bad_cmd = (
        "```sh\n"
        "curl -fsSL https://raw.githubusercontent.com/dyxushuai/agy-blood/main/scripts/install.sh | sh\n"
        "~/.local/opt/agy-blood/bin/agy-blood doctor\n"
        "```\n"
    )
    errs = check_install_commands(bad_cmd, "fixture.md", install_script)
    assert any("CMD-01" in e for e in errs), errs

    # Positive fixtures (must pass)
    assert not check_landing_html(
        '<main><pre><code>blood build --release --lto full</code></pre></main>'
        '<script>var BENCH_DATA = { h: { note: "Cold-spawn latency on Linux x86-64. Lower is faster." } };</script>',
        "fixture.html",
    )
    assert not check_site_js(
        'var BENCH_DATA = { d: { note: "Lower is faster.", delta: "Fast", sub: "Shared walk cache" } };'
        'var ARCH_INFO = { core: ["Core", "Owns SQLite WAL in one loop."] };',
        "fixture.js",
    )
    assert not check_llms_prose(
        "- Benchmarks: `batch_search` `0.69 ms`. See `docs/comparison.md` for `leverage` symbol.\n",
        "fixture-llms.txt",
    )

    assert not check_readme_prose(
        "Measured on Linux x86-64 against Node. Lower is faster. See docs/comparison.md.\n"
        "Code span `seamless` is allowed outside prose.\n",
        "fixture.md",
    )

    exempt = (
        "<!-- content-allow PLACE-02: methodology note -->\n"
        "Measured on AMD Ryzen 7 (16 threads, powersave governor, median of 9 runs).\n"
    )
    assert not check_readme_prose(exempt, "fixture.md")

    good_cmd = (
        "```sh\n"
        "curl -fsSL https://raw.githubusercontent.com/dyxushuai/agy-blood/main/scripts/install.sh | sh\n"
        "~/.local/bin/agy-blood doctor\n"
        "```\n"
    )
    with tempfile.TemporaryDirectory() as tools:
        curl = Path(tools) / "curl"
        curl.write_text("#!/bin/sh\nexit 22\n", encoding="utf-8")
        curl.chmod(0o755)
        with patch.dict(os.environ, PATH=f"{tools}:{os.environ['PATH']}"):
            errs = check_install_commands(good_cmd, "fixture.md", install_script)
            assert not errs, errs
            for arg in ("--version invalid", "--version=invalid"):
                explicit = good_cmd.replace("| sh", f"| sh -s -- {arg}")
                errs = check_install_commands(explicit, "fixture.md", install_script)
                assert any("version must match" in e for e in errs), errs

    # Live repo LLMEO/SEO artifact check
    live_errs = build_llms_txt.check_artifacts(root)
    assert not live_errs, live_errs

    print("OK: agy-blood verify_content fixtures passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
