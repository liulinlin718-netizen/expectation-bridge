#!/usr/bin/env python3
"""Create a reproducible allowlisted ZIP and its SHA-256 checksum."""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

from distribution import PLUGIN_NAME, archive_files, release_files, safe_path


def build_demo(source: Path, output: Path) -> Path:
    """One offline HTML file using the same renderer as the live dashboard."""
    web = source / "web"
    html = (web / "index.html").read_text(encoding="utf-8")
    html = re.sub(r'<html\b', '<html data-demo', html, count=1)
    html = html.replace('<link rel="stylesheet" href="./style.css">', '<style>' + (web / "style.css").read_text(encoding="utf-8") + '</style>')
    scripts = []
    for name in ("demo.js", "app.js"):
        html = html.replace(f'<script src="./{name}" defer></script>', '')
        scripts.append((web / name).read_text(encoding="utf-8").replace('</script', '<\\/script'))
    html = html.replace('</body>', '<script>' + '\n'.join(scripts) + '</script></body>')
    destination = safe_path(output, f"{PLUGIN_NAME}-demo.html")
    destination.write_text(html, encoding="utf-8", newline="\n")
    return destination


def build_package(source: Path, output: Path) -> dict:
    source = source.absolute()
    files = release_files(source)
    version = json.loads((source / ".codex-plugin/plugin.json").read_text(encoding="utf-8"))["version"]
    output = output.absolute()
    archive = safe_path(output, f"{PLUGIN_NAME}-{version}.zip")
    output.mkdir(parents=True, exist_ok=True)
    demo = build_demo(source, output)
    return {"status": "packaged", "demo": str(demo), **archive_files(source, files, archive)}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--output", type=Path)
    args = parser.parse_args(argv)
    try:
        print(json.dumps(build_package(args.source, args.output or args.source / "dist"), ensure_ascii=False))
        return 0
    except (OSError, ValueError) as exc:
        print(json.dumps({"status": "failed", "error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
