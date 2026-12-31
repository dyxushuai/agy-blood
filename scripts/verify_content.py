#!/usr/bin/env python3
"""Tiered content and install-command contract gates for agy-blood."""

from __future__ import annotations

import json
import os
import re
import shlex
import subprocess
import tempfile
from pathlib import Path

CONDITION_CATEGORIES: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("governor", re.compile(r"\b(governor|powersave)\b", re.I)),
    ("sampling", re.compile(r"\bmedian of \d+|\b\d+ interleaved\b", re.I)),
    ("warmup", re.compile(r"\b\d+ warmups?\b", re.I)),
    ("cpu", re.compile(r"\b(Ryzen|Xeon|EPYC|Core i[3579]|Apple M\d)\b", re.I)),
    ("threads", re.compile(r"\b\d+ threads\b", re.I)),
    ("build", re.compile(r"--release\b|--lto\b|\bbuild profile\b", re.I)),
)

INVENTORY_CATEGORIES: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("file_count", re.compile(r"\b\d[\d,]*\s+(?:non-test|production|test)?\s*(?:`?\.\w+`?\s+)?files\b", re.I)),
    ("line_count", re.compile(r"\b\d[\d,]*\s+(?:non-test|production|test)\s+lines\b", re.I)),
    ("mutant_count", re.compile(r"\b\d[\d,]*\s+(?:negative-control\s+)?mutants?\b", re.I)),
    ("env_skip", re.compile(r"\b\d[\d,]*\s+env(?:ironment)?\s+skips?\b", re.I)),
    ("ci_gate", re.compile(r"\b\d+\s*/\s*\d+\s+CI\s+gates?\b", re.I)),
)

COMMIT_HASH_RE = re.compile(r"\bcommit\s+`?[0-9a-f]{7,}`?\b", re.I)

LANDING_FORBIDDEN: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("nproc", re.compile(r"\bnproc=", re.I)),
    ("load_avg", re.compile(r"\bload avg\b", re.I)),
    ("exit_code", re.compile(r"\bEXIT=\d+\b")),
    ("wal_pragma", re.compile(r"\bwal_autocheckpoint\b", re.I)),
    ("everystate_ver", re.compile(r"\beverystate\s+\d", re.I)),
    ("wave_tag", re.compile(r"\bwave\s+\d+\b", re.I)),
    ("clamped", re.compile(r"\bclamped\b", re.I)),
    ("mutant", re.compile(r"\bmutants?\b", re.I)),
    ("non_test", re.compile(r"\bnon-test\b", re.I)),
)

SLOP_TERMS = (
    "seamless",
    "elevate",
    "reimagined",
    "delve",
    "showcase",
    "landscape",
    "vibrant",
    "boasts",
    "serves as",
    "stands as",
    "not just",
    "crucial",
    "additionally",
    "foster",
    "pivotal",
    "underscore",
    "testament",
    "utilize",
    "leverage",
)
SLOP_RE = re.compile(
    r"\b(" + "|".join(re.escape(w) for w in SLOP_TERMS) + r")\b",
    re.I,
)

ALLOW_RE = re.compile(r"<!--\s*content-allow\s+([A-Z0-9-]+)\s*:\s*[^-]+-->")
URL_RE = re.compile(r"https?://[^\s)>\]]+")
CODE_SPAN_RE = re.compile(r"`[^`\n]+`")


def _has_allow(prev_line: str, rule_id: str) -> bool:
    m = ALLOW_RE.search(prev_line)
    return bool(m and m.group(1) == rule_id)


def _expand_home(raw: str, fake_home: str) -> str:
    cleaned = raw.strip("'\"")
    if cleaned.startswith("~/"):
        return str(Path(fake_home) / cleaned[2:])
    if cleaned.startswith("$HOME/"):
        return str(Path(fake_home) / cleaned[6:])
    if cleaned.startswith("${HOME}/"):
        return str(Path(fake_home) / cleaned[8:])
    return cleaned


def _check_prose_rules(scan_prose: str, scan_all: str, rel_path: str) -> list[str]:
    errors: list[str] = []
    cm = COMMIT_HASH_RE.search(scan_prose)
    if cm:
        errors.append(f"[PLACE-01] {rel_path}: contains commit hash ('{cm.group(0)}')")

    for label, pat in CONDITION_CATEGORIES:
        m = pat.search(scan_prose)
        if m:
            errors.append(f"[PLACE-02] {rel_path}: contains benchmark condition ({label}: '{m.group(0)}')")

    for label, pat in LANDING_FORBIDDEN:
        m = pat.search(scan_all)
        if m:
            errors.append(f"[META-01] {rel_path}: contains internal/audit phrase ({label}: '{m.group(0)}')")

    sm = SLOP_RE.search(scan_prose)
    if sm:
        errors.append(f"[SLOP-01] {rel_path}: contains banned AI-slop term ('{sm.group(0)}')")
    return errors


def check_landing_html(raw_html: str, rel_path: str) -> list[str]:
    no_style = re.sub(r"<style\b[^>]*>.*?</style>", "", raw_html, flags=re.S | re.I)
    body_only = re.sub(r"<script\b[^>]*>.*?</script>", "", no_style, flags=re.S | re.I)
    prose_only = re.sub(r"<pre\b[^>]*>.*?</pre>", " ", body_only, flags=re.S | re.I)
    prose_only = re.sub(r"<code\b[^>]*>.*?</code>", " ", prose_only, flags=re.S | re.I)
    prose_only = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", prose_only))
    visible_text = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", body_only))
    script_notes = " ".join(
        m.group(1) for m in re.finditer(r'note\s*:\s*"([^"]*)"', no_style)
    )
    scan_prose = f"{prose_only} {script_notes}".strip()
    scan_all = f"{visible_text} {script_notes}".strip()
    return _check_prose_rules(scan_prose, scan_all, rel_path)


def check_site_js(raw_js: str, rel_path: str) -> list[str]:
    fragments: list[str] = []
    for key in ("note", "delta", "sub"):
        for m in re.finditer(rf'\b{key}\s*:\s*"([^"]*)"', raw_js):
            fragments.append(m.group(1))
    arch_block = re.search(r"var\s+ARCH_INFO\s*=\s*\{(.*?)\};", raw_js, flags=re.S)
    if arch_block:
        fragments.extend(re.findall(r'"([^"]*)"', arch_block.group(1)))
    text = " ".join(fragments)
    return _check_prose_rules(text, text, rel_path)


def check_llms_prose(markdown: str, rel_path: str) -> list[str]:
    errors: list[str] = []
    in_fence = False
    for raw in markdown.splitlines():
        if raw.lstrip().startswith("```"):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        trimmed = raw.strip()
        if not trimmed or trimmed.startswith("<!--"):
            continue
        prose_no_urls = URL_RE.sub(" ", trimmed)
        prose = CODE_SPAN_RE.sub(" ", prose_no_urls)

        cm = COMMIT_HASH_RE.search(prose_no_urls)
        if cm:
            errors.append(f"[PLACE-01] {rel_path}: contains commit hash ('{cm.group(0)}')")
        cond_hits = [k for k, pat in CONDITION_CATEGORIES if pat.search(prose)]
        if len(cond_hits) >= 3:
            errors.append(f"[PLACE-02] {rel_path}: mixes {len(cond_hits)} test conditions ({', '.join(cond_hits)})")
        sm = SLOP_RE.search(prose)
        if sm:
            errors.append(f"[SLOP-01] {rel_path}: contains banned AI-slop term ('{sm.group(0)}')")
    return errors


def check_readme_prose(markdown: str, rel_path: str) -> list[str]:
    errors: list[str] = []
    in_fence = False
    in_methodology = False
    prev_line = ""
    for raw in markdown.splitlines():
        if raw.lstrip().startswith("```"):
            in_fence = not in_fence
            prev_line = raw
            continue
        if in_fence:
            prev_line = raw
            continue
        if re.match(r"^#{1,3}\s+", raw):
            in_methodology = bool(re.match(r"^#{2,3}\s+methodology\b", raw, re.I))
            prev_line = raw
            continue
        trimmed = raw.strip()
        if not trimmed or trimmed.startswith("<!--") or in_methodology:
            prev_line = raw
            continue

        prose_no_urls = URL_RE.sub(" ", trimmed)
        prose = CODE_SPAN_RE.sub(" ", prose_no_urls)

        cm = COMMIT_HASH_RE.search(prose_no_urls)
        if cm and not _has_allow(prev_line, "PLACE-01"):
            errors.append(f"[PLACE-01] {rel_path}: contains commit hash ('{cm.group(0)}') outside ## Methodology")

        cond_hits = [k for k, pat in CONDITION_CATEGORIES if pat.search(prose)]
        if len(cond_hits) >= 3 and not _has_allow(prev_line, "PLACE-02"):
            errors.append(f"[PLACE-02] {rel_path}: mixes {len(cond_hits)} test conditions ({', '.join(cond_hits)})")

        inv_hits = [k for k, pat in INVENTORY_CATEGORIES if pat.search(trimmed)]
        if len(inv_hits) >= 2 and not _has_allow(prev_line, "INV-01"):
            errors.append(f"[INV-01] {rel_path}: mixes {len(inv_hits)} inventory counts ({', '.join(inv_hits)})")

        sm = SLOP_RE.search(prose)
        if sm and not _has_allow(prev_line, "SLOP-01"):
            errors.append(f"[SLOP-01] {rel_path}: contains banned AI-slop term ('{sm.group(0)}')")

        prev_line = raw
    return errors


def check_install_commands(markdown: str, rel_path: str, install_script: Path) -> list[str]:
    errors: list[str] = []
    if not install_script.is_file():
        return errors

    for m in re.finditer(r"```(?:sh|bash)\r?\n(.*?)```", markdown, flags=re.S):
        block = m.group(1)
        install_line = next(
            (ln.strip() for ln in block.splitlines() if "dyxushuai/agy-blood/main/scripts/install.sh" in ln and re.search(r"\|\s*(?:ba)?sh\b", ln)),
            None,
        )
        if not install_line:
            continue

        dash = re.search(r"\|\s*(?:ba)?sh\s+-s\s+--\s+(.+)$", install_line)
        args = shlex.split(dash.group(1)) if dash else []
        # The command contract checks installation paths, independent of GitHub API availability.
        if not any(arg == "--version" or arg.startswith("--version=") for arg in args):
            metadata = install_script.parent.parent / "codemeta.json"
            try:
                version = json.loads(metadata.read_text(encoding="utf-8"))["version"]
            except (OSError, ValueError, KeyError, TypeError) as exc:
                errors.append(f"[CMD-01] {rel_path}: cannot read release version from codemeta.json: {exc}")
                continue
            args.extend(["--version", f"v{version}"])
        if "--dry-run" not in args:
            args.append("--dry-run")

        with tempfile.TemporaryDirectory(prefix="agy-cmd-contract-") as fake_home:
            env = dict(os.environ)
            env["HOME"] = fake_home
            proc = subprocess.run(
                ["bash", str(install_script), *args],
                env=env,
                text=True,
                capture_output=True,
                check=False,
            )
            if proc.returncode != 0:
                errors.append(f"[CMD-01] {rel_path}: install.sh dry-run failed ({proc.returncode}): {proc.stderr.strip()}")
                continue
            bm = re.search(r"^binary:\s*(.+)$", proc.stdout, flags=re.M)
            if not bm:
                continue
            actual_bin = bm.group(1).strip()
            for ln in block.splitlines():
                s = ln.strip()
                if not s or s.startswith("#") or s == install_line:
                    continue
                tm = re.match(r'^((?:"[^"]*"|\'[^\']*\'|\S+)/agy-blood)(?:\s|$)', s)
                if not tm:
                    continue
                invoked = _expand_home(tm.group(1), fake_home)
                if invoked != actual_bin:
                    errors.append(
                        f"[CMD-01] {rel_path}: invokes '{tm.group(1)}' ({invoked}) "
                        f"but install.sh --dry-run writes to '{actual_bin}'"
                    )
    return errors


def verify_content_contracts(root: Path) -> list[str]:
    errors: list[str] = []
    idx = root / "site" / "index.html"
    if idx.is_file():
        errors.extend(check_landing_html(idx.read_text(encoding="utf-8"), "site/index.html"))

    site_js = root / "site" / "site.js"
    if site_js.is_file():
        errors.extend(check_site_js(site_js.read_text(encoding="utf-8"), "site/site.js"))

    llms = root / "llms.txt"
    if llms.is_file():
        errors.extend(check_llms_prose(llms.read_text(encoding="utf-8"), "llms.txt"))

    install_script = root / "scripts" / "install.sh"
    readme = root / "README.md"
    if readme.is_file():
        md = readme.read_text(encoding="utf-8")
        errors.extend(check_readme_prose(md, "README.md"))
        errors.extend(check_install_commands(md, "README.md", install_script))
    return errors
