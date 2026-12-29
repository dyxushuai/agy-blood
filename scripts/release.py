#!/usr/bin/env python3
"""Bump and verify agy-blood release versions, dates, and generated artifacts."""

from __future__ import annotations

import argparse
import datetime as dt
import re
import sys
from pathlib import Path

SEMVER_RE = re.compile(r"^\d+\.\d+\.\d+(?:-[0-9A-Za-z.-]+)?$")
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")

VERSION_RULES: tuple[tuple[str, str, str], ...] = (
    ("agy/core/util.blood", r'(pub const VERSION: str = ")[^"]+(")', r"\g<1>{ver}\g<2>"),
    ("agy/core/package.blood", r'(    version: ")[^"]+(")', r"\g<1>{ver}\g<2>"),
    ("agy/rt/package.blood", r'(    version: ")[^"]+(")', r"\g<1>{ver}\g<2>"),
    ("app/package.blood", r'(    version: ")[^"]+(")', r"\g<1>{ver}\g<2>"),
    ("app/main.blood", r'(assert agy_core\.VERSION == ")[^"]+(")', r"\g<1>{ver}\g<2>"),
    ("CITATION.cff", r"(^version: )\S+", r"\g<1>{ver}"),
    ("codemeta.json", r'("version": ")[^"]+(")', r"\g<1>{ver}\g<2>"),
    ("README.md", r"(`agy-blood` `)[^`]+(`)", r"\g<1>{ver}\g<2>"),
    ("README.md", r"(--version v)[^`\s]+", r"\g<1>{ver}"),
    ("README.md", r"(\| Dimension \| `agy-blood` \(`)[^`]+(`\) \|)", r"\g<1>{ver}\g<2>"),
    ("SECURITY.md", r"(\(latest: `v)[^`]+(`\))", r"\g<1>{ver}\g<2>"),
    ("docs/cli-and-mcp.md", r"(`agy-blood` `)[^`]+(`)", r"\g<1>{ver}\g<2>"),
    ("docs/comparison.md", r"(\| Dimension \| `agy-blood` \(`)[^`]+(`\) \|)", r"\g<1>{ver}\g<2>"),
    ("llms.txt", r"(- Architecture \(`)[^`]+(`\):)", r"\g<1>{ver}\g<2>"),
    ("site/index.html", r'("softwareVersion": ")[^"]+(")', r"\g<1>{ver}\g<2>"),
    (
        "site/index.html",
        r'("downloadUrl": "https://github\.com/dyxushuai/agy-blood/releases/tag/v)[^"]+(")',
        r"\g<1>{ver}\g<2>",
    ),
    (
        "site/index.html",
        r'("releaseNotes": "https://github\.com/dyxushuai/agy-blood/releases/tag/v)[^"]+(")',
        r"\g<1>{ver}\g<2>",
    ),
)

DATE_RULES: tuple[tuple[str, str, str], ...] = (
    ("CITATION.cff", r"(^date-released: )\d{4}-\d{2}-\d{2}", r"\g<1>{date}"),
    ("codemeta.json", r'("dateModified": ")\d{4}-\d{2}-\d{2}(")', r"\g<1>{date}\g<2>"),
    ("site/sitemap.xml", r"(<lastmod>)\d{4}-\d{2}-\d{2}(</lastmod>)", r"\g<1>{date}\g<2>"),
)


def _read_canonical_version(root: Path) -> str:
    text = (root / "agy/core/util.blood").read_text(encoding="utf-8")
    m = re.search(r'pub const VERSION: str = "([^"]+)"', text)
    if not m:
        raise RuntimeError("could not find pub const VERSION in agy/core/util.blood")
    return m.group(1)


def _bump_file(path: Path, pattern: str, replacement: str, rel: str) -> None:
    text = path.read_text(encoding="utf-8")
    new_text, count = re.subn(pattern, replacement, text, flags=re.MULTILINE)
    if count == 0:
        raise RuntimeError(f"{rel}: pattern did not match: {pattern}")
    path.write_text(new_text, encoding="utf-8")


def bump_version(root: Path, ver: str, rel_date: str) -> None:
    if not SEMVER_RE.fullmatch(ver):
        raise ValueError(f"invalid semver '{ver}'")
    if not DATE_RE.fullmatch(rel_date):
        raise ValueError(f"invalid ISO date '{rel_date}'")
    for rel, pattern, repl_tmpl in VERSION_RULES:
        _bump_file(root / rel, pattern, repl_tmpl.format(ver=ver), rel)
    for rel, pattern, repl_tmpl in DATE_RULES:
        _bump_file(root / rel, pattern, repl_tmpl.format(date=rel_date), rel)

    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import build_llms_txt

    build_llms_txt.write_artifacts(root)


def check_release(root: Path, tag: str | None = None) -> list[str]:
    errors: list[str] = []
    ver = _read_canonical_version(root)
    if not SEMVER_RE.fullmatch(ver):
        errors.append(f"[version] canonical VERSION '{ver}' is not valid semver")

    if tag is not None:
        if not tag.startswith("v"):
            errors.append(f"[tag] release tag '{tag}' must start with 'v'")
        elif tag[1:] != ver:
            errors.append(f"[tag] release tag '{tag}' does not match canonical VERSION '{ver}'")

    for rel, pattern, _ in VERSION_RULES:
        fp = root / rel
        if not fp.is_file():
            errors.append(f"[missing] {rel}")
            continue
        text = fp.read_text(encoding="utf-8")
        matches = re.findall(pattern, text, flags=re.MULTILINE)
        if not matches:
            errors.append(f"[pattern] {rel}: did not match {pattern}")
            continue
        expected_re = pattern.replace(r"[^`]+", re.escape(ver)).replace(r'[^"]+', re.escape(ver)).replace(
            r"[^`\s]+", re.escape(ver)
        ).replace(r"\S+", re.escape(ver))
        if not re.search(expected_re, text, flags=re.MULTILINE):
            errors.append(f"[version] {rel}: does not match canonical version {ver} for {pattern}")

    cff_text = (root / "CITATION.cff").read_text(encoding="utf-8")
    cm_text = (root / "codemeta.json").read_text(encoding="utf-8")
    cff_date = re.search(r"^date-released: (\d{4}-\d{2}-\d{2})", cff_text, flags=re.MULTILINE)
    cm_date = re.search(r'"dateModified": "(\d{4}-\d{2}-\d{2})"', cm_text)
    if not cff_date or not cm_date:
        errors.append("[date] missing date-released in CITATION.cff or dateModified in codemeta.json")
    elif cff_date.group(1) != cm_date.group(1):
        errors.append(
            f"[date] CITATION.cff date-released ({cff_date.group(1)}) != codemeta.json dateModified ({cm_date.group(1)})"
        )

    install_text = (root / "app/install.blood").read_text(encoding="utf-8")
    if '"version":"\\${agy_core.VERSION}"' in install_text or '\\"version\\":\\"${agy_core.VERSION}\\"' not in install_text:
        errors.append("[hardcode] app/install.blood render_plugin_json must interpolate ${agy_core.VERSION}")

    e2e_text = (root / "scripts/dogfood-e2e.py").read_text(encoding="utf-8")
    if re.search(r'health",\s*\{\}\)\.get\("version"\)\s*==\s*"\d+\.\d+\.\d+"', e2e_text):
        errors.append("[hardcode] scripts/dogfood-e2e.py must not hardcode version in health assertions")

    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import build_llms_txt

    errors.extend(build_llms_txt.check_artifacts(root))
    return errors


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Bump or verify agy-blood release version consistency.")
    ap.add_argument("--root", type=Path, default=Path(__file__).resolve().parent.parent)
    mode = ap.add_mutually_exclusive_group(required=True)
    mode.add_argument("--bump", metavar="X.Y.Z", help="Update all version/date references and regenerate llms files")
    mode.add_argument("--check", action="store_true", help="Verify all version/date references and llms files")
    ap.add_argument("--date", metavar="YYYY-MM-DD", default=dt.date.today().isoformat())
    ap.add_argument("--tag", metavar="vX.Y.Z", default=None)
    args = ap.parse_args(argv)
    root = args.root.resolve()

    if args.bump:
        bump_version(root, args.bump, args.date)
        tag = f"v{args.bump}"
        errs = check_release(root, tag=tag)
        if errs:
            for e in errs:
                print(e, file=sys.stderr)
            print(f"FAIL: {len(errs)} release check error(s) after bump", file=sys.stderr)
            return 1
        print(f"OK: bumped to {args.bump} ({args.date}) and verified all release references")
        return 0

    errs = check_release(root, tag=args.tag)
    if errs:
        for e in errs:
            print(e, file=sys.stderr)
        print(f"FAIL: {len(errs)} release check error(s)", file=sys.stderr)
        return 1
    ver = _read_canonical_version(root)
    print(f"OK: release metadata consistent at {ver}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
