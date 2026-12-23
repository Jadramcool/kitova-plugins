#!/usr/bin/env python3
"""插件版本、市场索引与契约兼容性检查。

因为构建产物 ZIP 不再提交 Git：
- `pnpm run check:versions` 默认校验清单、APP_VERSION、索引版本号与契约兼容性；
- `pnpm run build:market` 构建后会传入 `--require-zips`，额外校验 ZIP 存在、SHA-256 与 artifact.json。
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from market_artifact import check_artifact, contract_lock, version_triplet  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
MARKET = ROOT / "market"
MARKET_PACKAGES = MARKET / "packages"
PACKAGES = ROOT / "packages"
INDEX = MARKET / "index.json"

APP_VERSION_RE = re.compile(r"""APP_VERSION\s*=\s*["']([^"']+)["']""")


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def check_plugin_versions() -> tuple[bool, str]:
    problems: list[str] = []
    checked = 0
    for src in sorted(PACKAGES.glob("*-src")):
        manifest_path = src / "plugin.json"
        if not manifest_path.exists():
            continue
        manifest = read_json(manifest_path)
        plugin_id = manifest.get("id", src.name)
        version = manifest.get("version")
        js_dir = src / "js"
        if not js_dir.is_dir():
            continue
        for js in sorted(js_dir.rglob("*.js")):
            for m in APP_VERSION_RE.finditer(js.read_text(encoding="utf-8")):
                checked += 1
                if m.group(1) != version:
                    rel = js.relative_to(src).as_posix()
                    problems.append(
                        f"{plugin_id}：plugin.json={version} 但 {rel} 里 APP_VERSION={m.group(1)}"
                    )
    if problems:
        return False, "；".join(problems)
    if not checked:
        return True, "无插件声明 APP_VERSION（跳过）"
    return True, f"{checked} 处 APP_VERSION 与清单一致"


def check_market(require_zips: bool) -> tuple[bool, str]:
    if not INDEX.exists():
        return False, f"缺少 {INDEX.relative_to(ROOT).as_posix()}"
    index = read_json(INDEX)
    entries = index.get("plugins") or []
    if not entries:
        return False, "索引里没有任何插件"
    problems: list[str] = []
    referenced: set[str] = set()
    verified_zips = 0
    for entry in entries:
        plugin_id = entry.get("id", "?")
        version = entry.get("version")
        download = entry.get("download") or ""
        if not download:
            problems.append(f"{plugin_id}：缺少 download 字段")
            continue
        manifest_path = PACKAGES / f"{plugin_id}-src" / "plugin.json"
        if not manifest_path.exists():
            problems.append(f"{plugin_id}：缺少源码清单 packages/{plugin_id}-src/plugin.json")
        else:
            manifest_version = read_json(manifest_path).get("version")
            if manifest_version != version:
                problems.append(
                    f"{plugin_id}：清单 version={manifest_version} 但索引 version={version}"
                )

        if download.startswith(("http://", "https://")):
            if require_zips:
                problems.append(f"{plugin_id}：本地校验期望相对路径 download，实际为 {download}")
            continue

        path = MARKET / download
        referenced.add(path.name)
        if version and str(version) not in path.name:
            problems.append(f"{plugin_id}：{path.name} 的文件名不含版本 {version}")

        if not path.exists():
            if require_zips:
                problems.append(f"{plugin_id}：{download} 不存在（先运行 pnpm run build:market）")
            continue

        verified_zips += 1
        actual = hashlib.sha256(path.read_bytes()).hexdigest()
        declared_sha = str(entry.get("sha256") or "")
        if actual != declared_sha:
            problems.append(
                f"{plugin_id}：sha256 不符（索引 {declared_sha[:16]}… / 实际 {actual[:16]}…）"
            )

    if require_zips and MARKET_PACKAGES.is_dir():
        orphans = sorted(p.name for p in MARKET_PACKAGES.glob("*.zip") if p.name not in referenced)
        if orphans:
            problems.append("存在未引用包：" + "、".join(orphans))
    if problems:
        return False, "；".join(problems)
    detail = f"{len(entries)} 个索引条目与源码清单一致"
    if verified_zips:
        detail += f"（已校验 {verified_zips} 个 ZIP 哈希）"
    return True, detail


def check_plugin_compat() -> tuple[bool, str]:
    lock = contract_lock(ROOT)
    host_version = str(lock.get("hostVersion") or "")
    api_version = int(lock.get("pluginApiVersion") or 1)
    host_triplet = version_triplet(host_version)
    if host_triplet is None:
        return False, f"contract-lock hostVersion '{host_version}' 无法解析"

    index = read_json(INDEX)
    entries = index.get("plugins") or []
    problems: list[str] = []
    for entry in entries:
        plugin_id = entry.get("id", "?")
        manifest_path = PACKAGES / f"{plugin_id}-src" / "plugin.json"
        if not manifest_path.exists():
            problems.append(f"{plugin_id}：缺少源码清单")
            continue
        manifest = read_json(manifest_path)
        declared_api = manifest.get("apiVersion", 1)
        if not isinstance(declared_api, int) or declared_api < 1:
            problems.append(f"{plugin_id}：apiVersion '{declared_api}' 无效")
        elif declared_api > api_version:
            problems.append(
                f"{plugin_id}：要求 API v{declared_api}，锁定宿主只支持到 v{api_version}"
            )
        min_host = manifest.get("minHostVersion")
        if min_host is not None:
            required = version_triplet(str(min_host))
            if required is None:
                problems.append(f"{plugin_id}：minHostVersion '{min_host}' 不是合法的 x.y.z")
            elif host_triplet < required:
                problems.append(
                    f"{plugin_id}：要求宿主 >= {min_host}，当前锁定为 {host_version}"
                )
    if problems:
        return False, "；".join(problems)
    return True, f"{len(entries)} 个插件兼容锁定宿主 {host_version} / API v{api_version}"


def check_market_artifact() -> tuple[bool, str]:
    host_version = str(contract_lock(ROOT).get("hostVersion") or "")
    problems = check_artifact(MARKET, PACKAGES, host_version)
    if problems:
        return False, "；".join(problems)
    return True, f"artifact.json 已锁定 {len(read_json(INDEX).get('plugins') or [])} 个插件（宿主 {host_version}）"


def main() -> int:
    try:
        sys.stdout.reconfigure(errors="replace")
    except (AttributeError, OSError):
        pass

    parser = argparse.ArgumentParser(description="Kitova Plugins 版本与市场一致性检查")
    parser.add_argument(
        "--require-zips",
        action="store_true",
        help="要求 market/packages/*.zip 全部存在且校验 SHA-256 与 artifact.json",
    )
    args = parser.parse_args()

    results = [
        ("① 插件清单与 APP_VERSION 一致", check_plugin_versions()),
        ("② 市场索引与源码/产物一致", check_market(args.require_zips)),
        ("③ 插件兼容锁定宿主", check_plugin_compat()),
    ]
    if args.require_zips:
        results.append(("④ 市场产物锁定一致", check_market_artifact()))

    failed = False
    for title, (ok, detail) in results:
        print(f"{'✓' if ok else '✗'} {title}：{detail}")
        failed = failed or not ok
    print()
    if failed:
        print("版本一致性检查未通过")
        return 1
    print("版本一致性检查通过")
    return 0


if __name__ == "__main__":
    sys.exit(main())
