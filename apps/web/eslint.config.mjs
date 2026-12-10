import { defineConfig, globalIgnores } from "eslint/config";
import js from "@eslint/js";
import next from "@next/eslint-plugin-next";
import reactHooks from "eslint-plugin-react-hooks";
import typescript from "typescript-eslint";

export default defineConfig([
  globalIgnores([".next/**", "next-env.d.ts", "test-results/**", "playwright-report/**"]),
  js.configs.recommended,
  ...typescript.configs.recommended,
  next.configs["core-web-vitals"],
  reactHooks.configs.flat.recommended,
]);
