// ES-module entry point for the browser tests; the implementation is browser.cjs.
//   node dashboard/tests/browser/smoke.mjs <base-url> [screenshot-dir]
import { createRequire } from "node:module";

const require = createRequire(import.meta.url);
require("./browser.cjs");
