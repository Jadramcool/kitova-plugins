#!/usr/bin/env python3
"""生成面向在线市场的发布目录 market/dist/（Release 资产 + 在线 index.json）。

会把相对路径 download（如 packages/foo-1.0.0.zip）改写为 GitHub Release 下载 URL：
    https://github.com/<repo>/releases/download/<tag>/foo-1.0.0.zip
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MARKET = ROOT / "market"
OUT = MARKET / "dist"


def main() -> int:
    try:
        sys.stdout.reconfigure(errors="replace")
    except (AttributeError, OSError):
        pass

    parser = argparse.ArgumentParser(description="生成在线市场发布目录")
    parser.add_argument(
        "--repo",
        default=os.environ.get("GITHUB_REPOSITORY") or "Jadramcool/kitova-plugins",
        help="GitHub 仓库（owner/name）",
    )
    parser.add_argument(
        "--tag",
        default="market-latest",
        help="GitHub Release tag（默认 market-latest）",
    )
    args = parser.parse_args()

    index_path = MARKET / "index.json"
    index = json.loads(index_path.read_text(encoding="utf-8"))
    if OUT.exists():
        shutil.rmtree(OUT)
    OUT.mkdir(parents=True)

    published_entries = []
    for entry in index.get("plugins") or []:
        rel = str(entry.get("download") or "")
        archive = MARKET / rel
        if not archive.is_file():
            raise SystemExit(f"缺少插件包：{archive}（请先运行 pnpm run build:market）")
        sha = hashlib.sha256(archive.read_bytes()).hexdigest()
        shutil.copy2(archive, OUT / archive.name)

        updated = dict(entry)
        updated["download"] = f"https://github.com/{args.repo}/releases/download/{args.tag}/{archive.name}"
        updated["sha256"] = sha
        published_entries.append(updated)

    published_index = {
        "apiVersion": index.get("apiVersion", 1),
        "plugins": published_entries,
    }
    (OUT / "index.json").write_text(
        json.dumps(published_index, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    artifact = MARKET / "artifact.json"
    if artifact.is_file():
        shutil.copy2(artifact, OUT / "artifact.json")

    print(f"已生成在线市场产物：{OUT}（共 {len(published_entries)} 个插件）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
