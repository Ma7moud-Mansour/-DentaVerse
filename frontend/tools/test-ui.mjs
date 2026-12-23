import { build } from "esbuild";
import { spawnSync } from "node:child_process";
await build({
  entryPoints: ["component-tests/lab.test.jsx"],
  outfile: ".component-cache/lab-tests.cjs",
  bundle: true,
  platform: "node",
  format: "cjs",
  jsx: "automatic",
  external: ["jsdom"],
});
const result = spawnSync(
  process.execPath,
  ["--test", "--test-force-exit", ".component-cache/lab-tests.cjs"],
  { stdio: "inherit" },
);
process.exitCode = result.status ?? 1;
