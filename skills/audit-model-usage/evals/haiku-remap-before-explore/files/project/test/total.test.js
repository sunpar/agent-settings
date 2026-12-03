import { test } from "node:test";
import assert from "node:assert/strict";
import { total } from "../total.js";

test("sums quantity times price", () => {
  assert.equal(total([{ qty: 2, price: 3 }, { qty: 1, price: 4 }]), 10);
});
