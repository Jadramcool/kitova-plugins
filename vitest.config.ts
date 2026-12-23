import { defineConfig } from "vitest/config";
import vue from "@vitejs/plugin-vue";

export default defineConfig({
  plugins: [vue()],
  test: {
    environment: "happy-dom",
    include: [
      "packages/qrcode-src/src/**/*.test.ts",
      "packages/text-kit-src/src/**/*.test.ts",
      "packages/image-toolkit-src/src/**/*.test.ts",
      "packages/file-toolkit-src/src/**/*.test.ts",
      "packages/api-workbench-src/src/**/*.test.ts",
      "packages/flutter-packager-src/src/**/*.test.ts",
      "packages/network-toolbox-src/src/**/*.test.ts",
      "packages/sys-ai-monitor-src/src/**/*.test.ts",
      "packages/local-search-src/src/**/*.test.ts",
      "packages/*-src/__tests__/*.test.js",
    ],
    globals: false,
  },
});
