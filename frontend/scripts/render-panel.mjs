// Renders the "Explain this decision" panel to HTML from an incident state on stdin. Used by the backend tests.
import { readFileSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { runnerImport } from "vite";

const root = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const state = JSON.parse(readFileSync(0, "utf8"));
const { module } = await runnerImport(resolve(root, "src/components/ExplainDecisionPanel.tsx"), {
  root,
  configFile: false,
  logLevel: "error",
});
process.stdout.write(renderToStaticMarkup(createElement(module.ExplainDecisionPanel, { state })));
