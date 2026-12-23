#!/usr/bin/env python3
"""从 Kitova 宿主仓库同步共享样式、displayScale 与插件契约文件。

用法：
    python scripts/sync_from_host.py                  # 默认读取 ../Kitova
    python scripts/sync_from_host.py --host D:/Kitova # 指定宿主路径
    python scripts/sync_from_host.py --check          # 只检查是否与宿主一致
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SHARED = ROOT / "shared"
LOCK_FILE = SHARED / "contract-lock.json"

FILES = [
    ("src/lib/displayScale.ts", "shared/displayScale.ts"),
    ("src/styles/tokens.css", "shared/styles/tokens.css"),
    ("src/styles/base.css", "shared/styles/base.css"),
    ("plugin-sdk/schema/plugin.schema.json", "shared/sdk/plugin.schema.json"),
    ("plugin-sdk/types/kitova-globals.d.ts", "shared/sdk/kitova-globals.d.ts"),
]

HOST_API_RE = re.compile(r"pub const PLUGIN_API_VERSION:\s*u32\s*=\s*(\d+)\s*;")


def sha256_normalized(path: Path) -> str:
    data = path.read_bytes().replace(b"\r\n", b"\n").replace(b"\r", b"\n")
    return hashlib.sha256(data).hexdigest()


def read_host_metadata(host: Path) -> tuple[str, int]:
    pkg = json.loads((host / "package.json").read_text(encoding="utf-8"))
    host_version = str(pkg.get("version") or "")
    plugin_rs = (host / "src-tauri" / "src" / "core" / "plugin.rs").read_text(encoding="utf-8")
    match = HOST_API_RE.search(plugin_rs)
    if not match:
        raise SystemExit("无法从宿主 src-tauri/src/core/plugin.rs 读取 PLUGIN_API_VERSION")
    return host_version, int(match.group(1))


def main() -> int:
    try:
        sys.stdout.reconfigure(errors="replace")
    except (AttributeError, OSError):
        pass

    parser = argparse.ArgumentParser(description="从 Kitova 宿主仓库同步 shared/ 与契约")
    parser.add_argument(
        "--host",
        default=os.environ.get("KITOVA_HOST_DIR") or str(ROOT.parent / "Kitova"),
        help="Kitova 宿主仓库路径（默认 ../Kitova 或 $KITOVA_HOST_DIR）",
    )
    parser.add_argument("--check", action="store_true", help="只检查差异，不写入")
    args = parser.parse_args()

    host = Path(args.host).resolve()
    if not (host / "package.json").is_file():
        raise SystemExit(f"找不到 Kitova 宿主仓库：{host}")

    host_version, api_version = read_host_metadata(host)
    diffs: list[str] = []
    file_hashes: dict[str, str] = {}

    for src_rel, dst_rel in FILES:
        src = host / src_rel
        dst = ROOT / dst_rel
        if not src.is_file():
            raise SystemExit(f"宿主缺少源文件：{src}")
        src_hash = sha256_normalized(src)
        file_hashes[dst_rel] = src_hash
        if not dst.is_file() or sha256_normalized(dst) != src_hash:
            diffs.append(dst_rel)
            if not args.check:
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(src, dst)
                print(f"已同步 {dst_rel}")

    lock = {
        "schemaVersion": 1,
        "hostVersion": host_version,
        "pluginApiVersion": api_version,
        "files": file_hashes,
    }
    lock_text = json.dumps(lock, ensure_ascii=False, indent=2) + "\n"
    if not LOCK_FILE.is_file() or LOCK_FILE.read_text(encoding="utf-8") != lock_text:
        diffs.append("shared/contract-lock.json")
        if not args.check:
            LOCK_FILE.write_text(lock_text, encoding="utf-8", newline="\n")
            print("已更新 shared/contract-lock.json")

    if args.check:
        if diffs:
            print("以下共享文件与宿主不一致：" + "、".join(diffs))
            return 1
        print(f"共享文件与宿主一致（宿主 {host_version} / API v{api_version}）")
        return 0

    if not diffs:
        print(f"所有共享文件已是最新（宿主 {host_version} / API v{api_version}）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
