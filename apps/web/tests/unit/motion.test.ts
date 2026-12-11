import assert from "node:assert/strict";
import { test } from "node:test";
import { resultDelay } from "../../src/features/nearby/motion.ts";

test("result entrances follow reading order and cap the delay on longer lists", () => {
  assert.deepEqual([0, 1, 2, 5, 7, 99].map(resultDelay),
    ["0ms", "20ms", "40ms", "100ms", "100ms", "100ms"]);
});
