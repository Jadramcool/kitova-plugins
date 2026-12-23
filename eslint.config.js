import pluginVue from "eslint-plugin-vue";
import { withVueTs, vueTsConfigs } from "@vue/eslint-config-typescript";
import skipFormatting from "@vue/eslint-config-prettier/skip-formatting";

export default withVueTs(
  {
    name: "kitova-plugins/ignores",
    ignores: [
      "node_modules/**",
      "scripts/**",
      "shared/**",
      "market/**",
      "packages/**/target/**",
      "packages/*-src/dist/**",
      "packages/qrcode-src/**",
      "packages/*-src/js/app.js",
      "packages/*-src/js/ui/**",
    ],
  },
  pluginVue.configs["flat/essential"],
  vueTsConfigs.recommended,
  skipFormatting,
  {
    name: "kitova-plugins/rules",
    rules: {
      "vue/multi-word-component-names": "off",
      "@typescript-eslint/no-unused-vars": [
        "error",
        { argsIgnorePattern: "^_", varsIgnorePattern: "^_" },
      ],
    },
  },
);
