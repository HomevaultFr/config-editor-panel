import js from "@eslint/js";
import globals from "globals";

const commonRules = {
  "no-unused-vars": [
    "error",
    {
      argsIgnorePattern: "^_",
      caughtErrorsIgnorePattern: "^_",
    },
  ],
};

export default [
  {
    ignores: ["node_modules/", "graphify-out/", "playwright-report/", "test-results/"],
  },
  js.configs.recommended,
  {
    files: ["custom_components/config_editor/www/**/*.js"],
    languageOptions: {
      ecmaVersion: 2024,
      sourceType: "module",
      globals: globals.browser,
    },
    rules: commonRules,
  },
  {
    files: ["tests/**/*.mjs", "playwright.config.mjs"],
    languageOptions: {
      ecmaVersion: 2024,
      sourceType: "module",
      globals: {
        ...globals.browser,
        ...globals.node,
      },
    },
    rules: commonRules,
  },
];
