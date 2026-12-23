#!/usr/bin/env python3
"""市场产物锁定：确定性 ZIP、插件源码摘要与 artifact.json。"""

from __future__ import annotations

import hashlib
import io
import json
import os
import re
import zipfile
from pathlib import Path

SCHEMA_VERSION = 1
ARTIFACT_NAME = "artifact.json"

SKIP_DIRS = {"target", "node_modules", "dist", ".visual-qa", "__tests__", "tests", "__pycache__"}
SKIP_FILE_NAMES = {"README.md"}
SKIP_FILE_SUFFIXES = (".test.ts", ".test.js")

TRIPLET_RE = re.compile(r"^(\d+)\.(\d+)\.(\d+)$")


def contract_lock(root: Path) -> dict:
    return json.loads((root / "shared" / "contract-lock.json").read_text(encoding="utf-8"))


def host_version(root: Path) -> str:
    return str(contract_lock(root).get("hostVersion") or "")


def version_triplet(value: str) -> tuple[int, int, int] | None:
    core = re.split(r"[-+]", value.strip(), maxsplit=1)[0]
    match = TRIPLET_RE.match(core)
    if not match:
        return None
    return tuple(int(part) for part in match.groups())  # type: ignore[return-value]


def source_digest(src: Path) -> str:
    if not src.is_dir():
        raise SystemExit(f"插件源码目录不存在：{src}")
    digest = hashlib.sha256()
    for root, dirs, files in os.walk(src):
        dirs[:] = sorted(name for name in dirs if name not in SKIP_DIRS)
        for name in sorted(files):
            if name in SKIP_FILE_NAMES or name.endswith(SKIP_FILE_SUFFIXES):
                continue
            path = Path(root) / name
            relative = path.relative_to(src).as_posix()
            data = path.read_bytes()
            try:
                text = data.decode("utf-8")
            except UnicodeDecodeError:
                payload = data
            else:
                payload = text.replace("\r\n", "\n").replace("\r", "\n").encode("utf-8")
            digest.update(relative.encode("utf-8"))
            digest.update(b"\0")
            digest.update(payload)
            digest.update(b"\0")
    return digest.hexdigest()


def normalize_zip(path: Path) -> bool:
    with zipfile.ZipFile(path) as source:
        entries = [
            (info.filename, source.read(info.filename))
            for info in source.infolist()
            if not info.is_dir()
        ]
    entries.sort(key=lambda item: item[0])

    buffer = io.BytesIO()
    with zipfile.ZipFile(
        buffer, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9
    ) as target:
        for name, data in entries:
            info = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.create_system = 0
            info.external_attr = 0o100644 << 16
            target.writestr(info, data)

    normalized = buffer.getvalue()
    if path.read_bytes() == normalized:
        return False
    path.write_bytes(normalized)
    return True


def normalize_market_zips(market: Path) -> int:
    index = json.loads((market / "index.json").read_text(encoding="utf-8"))
    changed = 0
    for entry in index.get("plugins") or []:
        archive = market / str(entry.get("download") or "")
        if archive.is_file() and normalize_zip(archive):
            changed += 1
    return changed


def build_artifact(market: Path, packages: Path, version: str) -> dict:
    index_path = market / "index.json"
    index = json.loads(index_path.read_text(encoding="utf-8"))
    plugins = []
    for entry in index.get("plugins") or []:
        plugin_id = entry.get("id", "?")
        src = packages / f"{plugin_id}-src"
        plugins.append(
            {
                "id": plugin_id,
                "version": entry.get("version"),
                "sourceSha256": source_digest(src),
            }
        )
    return {
        "schemaVersion": SCHEMA_VERSION,
        "hostVersion": version,
        "indexSha256": hashlib.sha256(index_path.read_bytes()).hexdigest(),
        "plugins": plugins,
    }


def write_artifact(market: Path, packages: Path, version: str) -> Path:
    path = market / ARTIFACT_NAME
    artifact = build_artifact(market, packages, version)
    path.write_text(
        json.dumps(artifact, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    return path


def check_artifact(market: Path, packages: Path, version: str) -> list[str]:
    path = market / ARTIFACT_NAME
    if not path.is_file():
        return [f"缺少 {path.name}（先运行 pnpm run build:market）"]
    try:
        artifact = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        return [f"{path.name} 无法解析：{error}"]

    problems: list[str] = []
    if artifact.get("schemaVersion") != SCHEMA_VERSION:
        problems.append(
            f"{path.name} schemaVersion={artifact.get('schemaVersion')}，期望 {SCHEMA_VERSION}"
        )
    locked_version = str(artifact.get("hostVersion") or "")
    locked_triplet = version_triplet(locked_version)
    current_triplet = version_triplet(version)
    if locked_triplet is None or current_triplet is None:
        problems.append(
            f"{path.name} hostVersion='{locked_version}' 或目标宿主 '{version}' 无法解析"
        )
    elif current_triplet < locked_triplet:
        problems.append(
            f"{path.name} 由更新宿主 {locked_version} 生成，当前锁定宿主 {version} 可能不兼容"
        )

    index_path = market / "index.json"
    actual_index = hashlib.sha256(index_path.read_bytes()).hexdigest()
    if artifact.get("indexSha256") != actual_index:
        problems.append(f"{path.name} indexSha256 与当前 index.json 不一致")

    index = json.loads(index_path.read_text(encoding="utf-8"))
    expected = {entry.get("id"): entry for entry in index.get("plugins") or []}
    locked = artifact.get("plugins") or []
    locked_ids = [item.get("id") for item in locked]
    if len(locked_ids) != len(expected) or set(locked_ids) != set(expected):
        problems.append(
            f"{path.name} 插件列表与 index.json 不一致"
            f"（锁定 {len(locked_ids)} 个 / 索引 {len(expected)} 个）"
        )
        return problems

    for item in locked:
        plugin_id = item.get("id")
        entry = expected[plugin_id]
        if item.get("version") != entry.get("version"):
            problems.append(
                f"{plugin_id}：artifact 版本 {item.get('version')} 与索引 {entry.get('version')} 不一致"
            )
        src = packages / f"{plugin_id}-src"
        if not src.is_dir():
            problems.append(f"{plugin_id}：源码目录不存在，无法校验源码摘要")
            continue
        actual = source_digest(src)
        if item.get("sourceSha256") != actual:
            problems.append(
                f"{plugin_id}：源码已变化但 artifact.json 未重新生成（先运行 pnpm run build:market）"
            )
    return problems
