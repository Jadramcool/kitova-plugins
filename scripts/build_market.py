#!/usr/bin/env python3
"""构建当前市场索引中的全部插件包，生成确定性 ZIP、artifact.json 并校验。"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from market_artifact import host_version, normalize_market_zips, write_artifact  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
MARKET = ROOT / "market"
PACKAGES = ROOT / "packages"
INDEX = MARKET / "index.json"

BUILDERS = {
    "json-formatter": "build_json_plugin.py",
    "image-toolkit": "build_image_toolkit_plugin.py",
    "file-toolkit": "build_file_toolkit_plugin.py",
    "api-workbench": "build_api_workbench_plugin.py",
    "network-toolbox": "build_network_toolbox_plugin.py",
    "local-search": "build_local_search_plugin.py",
    "flutter-packager": "build_flutter_packager_plugin.py",
    "sys-ai-monitor": "build_sys_ai_plugin.py",
    "scene-switcher": "build_scene_switcher_plugin.py",
}


def run(script: str, *args: str) -> None:
    command = [sys.executable, str(ROOT / "scripts" / script), *args]
    print("+", " ".join(command))
    env = os.environ.copy()
    env["PYTHONIOENCODING"] = "utf-8"
    subprocess.run(command, cwd=ROOT, check=True, env=env)


def load_entries() -> list[dict]:
    index = json.loads(INDEX.read_text(encoding="utf-8"))
    entries = index.get("plugins") or []
    if not entries:
        raise SystemExit("市场索引没有任何插件")
    return entries


def validate(entries: list[dict]) -> None:
    problems: list[str] = []
    for entry in entries:
        plugin_id = entry.get("id", "?")
        builder = BUILDERS.get(plugin_id)
        if builder is None:
            problems.append(f"{plugin_id}：缺少构建脚本映射")
            continue
        if not (ROOT / "scripts" / builder).is_file():
            problems.append(f"{plugin_id}：构建脚本 {builder} 不存在")
        source = PACKAGES / f"{plugin_id}-src" / "plugin.json"
        if not source.is_file():
            problems.append(f"{plugin_id}：缺少源码清单 {source.relative_to(ROOT).as_posix()}")
    if problems:
        raise SystemExit("构建映射校验失败：\n- " + "\n- ".join(problems))
    print(f"构建映射校验通过：{len(entries)} 个在架插件")


def refresh_index_hashes(market: Path) -> None:
    """规范化 ZIP 会改变字节内容；按最新文件重算 SHA-256 并写回 index.json。"""
    index_path = market / "index.json"
    index = json.loads(index_path.read_text(encoding="utf-8"))
    for entry in index.get("plugins") or []:
        archive = market / str(entry.get("download") or "")
        if archive.is_file():
            entry["sha256"] = hashlib.sha256(archive.read_bytes()).hexdigest()
    index_path.write_text(
        json.dumps(index, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
        newline="\n",
    )


def main() -> int:
    try:
        sys.stdout.reconfigure(errors="replace")
    except (AttributeError, OSError):
        pass

    parser = argparse.ArgumentParser(description="构建 Kitova 市场插件包")
    parser.add_argument(
        "--check",
        action="store_true",
        help="只校验索引、构建脚本映射和源码目录，不执行构建",
    )
    args = parser.parse_args()

    entries = load_entries()
    validate(entries)
    if args.check:
        return 0

    for entry in entries:
        run(BUILDERS[entry["id"]])
    normalized = normalize_market_zips(MARKET)
    if normalized:
        print(f"规范化 {normalized} 个 ZIP（固定时间戳与文件顺序）")
    refresh_index_hashes(MARKET)
    artifact = write_artifact(MARKET, PACKAGES, host_version(ROOT))
    print(f"市场锁定已写入 {artifact.relative_to(ROOT).as_posix()}")
    run("check_versions.py", "--require-zips")
    return 0


if __name__ == "__main__":
    sys.exit(main())
