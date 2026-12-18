// Benchmark of common(): the same input on every run.
const { common } = require(process.cwd() + "/common.js");

const a = Array.from({ length: 30000 }, (_, i) => i * 2);
const b = Array.from({ length: 20000 }, (_, i) => i * 3);
if (common(a, b).length !== 10000) throw new Error("wrong result");
