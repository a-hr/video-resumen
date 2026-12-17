import js from "@eslint/js";
import reactHooks from "eslint-plugin-react-hooks";
import { reactRefresh } from "eslint-plugin-react-refresh";
import { defineConfig, globalIgnores } from "eslint/config";
import tseslint from "typescript-eslint";

// main → app → {video, album} → shared: cada capa solo importa de las que tiene debajo.
const ABOVE = {
  app: [],
  video: ["app", "album"],
  album: ["app", "video"],
  shared: ["app", "video", "album"],
};

/** @type {import("eslint").Linter.Config[]} */
const layers = Object.entries(ABOVE).map(([layer, forbidden]) => ({
  files: [`src/${layer}/**/*.{ts,tsx}`],
  rules: {
    "no-restricted-imports": [
      "error",
      {
        patterns: [
          {
            regex: "^(\\.\\./)+(app|video|album|shared)/",
            message: "Entre carpetas de primer nivel se importa con «@/».",
          },
          {
            regex: `^@/${layer}/`,
            message: "Dentro de la misma carpeta de primer nivel se importa con rutas relativas.",
          },
          ...forbidden.map((other) => ({
            regex: `^@/${other}/`,
            message: `«${layer}» no puede importar de «${other}».`,
          })),
        ],
      },
    ],
  },
}));

export default defineConfig(
  globalIgnores(["dist"]),
  js.configs.recommended,
  {
    files: ["src/**/*.{ts,tsx}"],
    extends: [
      tseslint.configs.recommendedTypeChecked,
      reactHooks.configs.flat.recommended,
      reactRefresh.configs.vite(),
    ],
    languageOptions: {
      parserOptions: { projectService: true, tsconfigRootDir: import.meta.dirname },
    },
  },
  { files: ["*.ts"], extends: [tseslint.configs.recommended] },
  layers,
);
