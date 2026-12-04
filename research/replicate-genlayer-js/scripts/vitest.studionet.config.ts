// Copied into the patched genlayer-js checkout by run_all.sh step 10 (not part of any patch).
// Runs tests/smoke.test.ts in one forked process with scripts/throttle_fetch.mjs as a setup file,
// so every studionet request is spaced, User-Agent tagged and logged (RJS_THROTTLE_LOG).
import {defineConfig} from "vitest/config";
import path from "path";

export default defineConfig({
  test: {
    globals: true,
    environment: "node",
    include: ["tests/smoke.test.ts"],
    testTimeout: 120_000,
    setupFiles: [process.env.RJS_THROTTLE_MODULE as string],
    pool: "forks",
    poolOptions: {forks: {singleFork: true}},
    fileParallelism: false,
  },
  resolve: {alias: {"@": path.resolve(__dirname, "./src")}},
});
