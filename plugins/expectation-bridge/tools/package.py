#!/usr/bin/env python3
"""Create a reproducible allowlisted ZIP and its SHA-256 checksum."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
import tempfile
import zipfile
from pathlib import Path

from distribution import PLUGIN_NAME, release_files, safe_path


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
    destination.write_text(html, encoding="utf-8")
    return destination


def build_package(source: Path, output: Path) -> dict:
    source = source.absolute()
    files = release_files(source)
    version = json.loads((source / ".codex-plugin/plugin.json").read_text(encoding="utf-8"))["version"]
    output = output.absolute()
    archive = safe_path(output, f"{PLUGIN_NAME}-{version}.zip")
    checksum = safe_path(output, archive.name + ".sha256")
    output.mkdir(parents=True, exist_ok=True)
    demo = build_demo(source, output)
    descriptor, temporary = tempfile.mkstemp(prefix=".release-", suffix=".zip", dir=output)
    os.close(descriptor)
    try:
        with zipfile.ZipFile(temporary, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as bundle:
            for relative in files:
                info = zipfile.ZipInfo(f"{PLUGIN_NAME}/{relative}", date_time=(2020, 1, 1, 0, 0, 0))
                info.compress_type = zipfile.ZIP_DEFLATED
                info.external_attr = 0o100644 << 16
                bundle.writestr(info, safe_path(source, relative).read_bytes())
        digest = hashlib.sha256(Path(temporary).read_bytes()).hexdigest()
        os.replace(temporary, archive)
        checksum.write_text(f"{digest}  {archive.name}\n", encoding="ascii")
    finally:
        Path(temporary).unlink(missing_ok=True)
    return {"status": "packaged", "archive": str(archive), "sha256": digest, "checksum": str(checksum), "files": len(files), "demo": str(demo)}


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
