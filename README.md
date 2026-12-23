# Kitova Plugins

Kitova 官方插件与在线市场仓库。与宿主仓库 `Kitova` 完全解耦：

- `packages/*-src/`：插件源码（纯 JS 与 Vue + Rust sidecar 插件）。
- `shared/`：从宿主同步的公共样式（`tokens.css` / `base.css`）、分辨率缩放脚本（`displayScale.ts`）以及契约定义（`sdk/plugin.schema.json` / `sdk/kitova-globals.d.ts`）。
- `market/`：市场索引 `index.json` 与源码摘要锁 `artifact.json`。构建产物 ZIP 不提交 Git，由 GitHub Actions 发布到 Release `market-latest`。

## 常用命令

```bash
pnpm install
pnpm run sync:host      # 从 ../Kitova 同步 shared/ 与 SDK 契约
pnpm run check          # 版本/契约校验 + lint + vitest + 插件构建与 Rust sidecar 测试
pnpm run build:market   # 构建全部在架插件 ZIP 并刷新 market/index.json 与 artifact.json
```

## 本地联调

运行 `pnpm run build:market` 后，在 Kitova 宿主的「市场源」中添加本地路径：

```text
<kitova-plugins>/market/index.json
```

## 在线发布

推送 `market/**`、`packages/**`、`shared/**` 或 `scripts/**` 到 `main` 时，也可手动触发 `.github/workflows/release.yml`：构建全部在架插件 ZIP、生成带 GitHub Release 下载 URL 与 SHA-256 的 `index.json`，并覆盖上传到 `market-latest` Release。
