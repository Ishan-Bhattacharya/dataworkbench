import js from "@eslint/js";
import sonarjs from "eslint-plugin-sonarjs";
import tseslint from "typescript-eslint";

const inlineFunction = ":matches(ArrowFunctionExpression, FunctionExpression)";

function ban(selector, message) {
  return { selector, message };
}

export default tseslint.config(
  { ignores: [".venv/", "databench-dev/", "graphify-out/", "target/", "**/dist/"] },
  { linterOptions: { noInlineConfig: true, reportUnusedDisableDirectives: "error" } },
  {
    files: ["**/*.{js,ts,tsx}"],
    extends: [js.configs.recommended],
    plugins: { sonarjs },
    rules: {
      "max-depth": ["error", 2],
      "max-nested-callbacks": ["error", 2],
      "no-cond-assign": ["error", "always"],
      "no-dupe-else-if": "error",
      "no-nested-ternary": "error",
      "no-redeclare": "error",
      "no-restricted-syntax": [
        "error",
        ban(
          "ThrowStatement > NewExpression > Literal[value=/not.?implemented/i]",
          "No stubs. Implement this.",
        ),
        ban("ConditionalExpression", "No ternaries. Use an if statement."),
        ban(`:matches(CallExpression, NewExpression) > ${inlineFunction}`, "Name this callback."),
        ban(`JSXExpressionContainer > ${inlineFunction}`, "Name this handler."),
        ban(
          "JSXExpressionContainer > :matches(LogicalExpression, BinaryExpression, ObjectExpression)",
          "Compute this value above the JSX.",
        ),
      ],
      "sonarjs/no-duplicated-branches": "error",
      "sonarjs/no-identical-conditions": "error",
      "sonarjs/no-identical-expressions": "error",
      "sonarjs/no-identical-functions": ["error", 3],
    },
  },
  {
    files: ["**/*.{ts,tsx}"],
    extends: [tseslint.configs.strictTypeChecked, tseslint.configs.stylisticTypeChecked],
    languageOptions: {
      parserOptions: { projectService: true, tsconfigRootDir: import.meta.dirname },
    },
    rules: {
      "no-redeclare": "off",
      "@typescript-eslint/no-redeclare": "error",
      "@typescript-eslint/explicit-module-boundary-types": "error",
    },
  },
);
