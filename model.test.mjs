import test from "node:test";
import assert from "node:assert/strict";
import { estimate } from "./model.mjs";
test("worked example", () => { assert.deepEqual(estimate(14,2), {count:2, percent:67}); });
test("boundary examples", () => { assert.equal(estimate(0,7).count,0); assert.equal(estimate(30,0).count,3); });
test("invalid totals and incomplete input", () => {
  assert.throws(() => estimate(31,2), RangeError);
  assert.throws(() => estimate(NaN, 2), RangeError);
  assert.throws(() => estimate(1.5, 2), RangeError);
});

