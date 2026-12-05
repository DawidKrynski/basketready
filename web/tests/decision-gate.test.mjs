import assert from "node:assert/strict";
import test from "node:test";
import { DecisionGate } from "../src/decision-gate.ts";

function verifiedGate(version = "plan-v1") {
  const gate = new DecisionGate();
  assert.equal(gate.acceptPlan(gate.beginRefresh(), version), true);
  return gate;
}

test("no decision is permitted before a successful plan read", () => {
  const gate = new DecisionGate();
  assert.equal(gate.canDecide(undefined), false);
  assert.equal(gate.canDecide("plan-v1"), false);
  assert.equal(gate.beginDecision("plan-v1"), false);
});

test("only the exact verified plan version can authorize a decision", () => {
  const gate = verifiedGate();
  assert.equal(gate.canDecide("plan-v1"), true);
  assert.equal(gate.canDecide("plan-v0"), false);
  assert.equal(gate.canDecide(undefined), false);
  assert.equal(gate.beginDecision("plan-v0"), false);
  assert.equal(gate.canDecide("plan-v1"), true);
});

test("refresh immediately blocks the old plan and failed reads cannot restore it", () => {
  const gate = verifiedGate();
  gate.beginRefresh();
  assert.equal(gate.canDecide("plan-v1"), false);
  gate.invalidate();
  assert.equal(gate.beginDecision("plan-v1"), false);
});

test("an uncertain write stays blocked across repeated panel reviews", () => {
  const gate = verifiedGate();
  assert.equal(gate.beginDecision("plan-v1"), true);
  for (let review = 0; review < 3; review += 1) {
    assert.equal(gate.canDecide("plan-v1"), false);
    assert.equal(gate.beginDecision("plan-v1"), false);
  }
});

test("a fresh read after an uncertain write can verify the same unchanged version", () => {
  const gate = verifiedGate();
  gate.beginDecision("plan-v1");
  assert.equal(gate.acceptPlan(gate.beginRefresh(), "plan-v1"), true);
  assert.equal(gate.beginDecision("plan-v1"), true);
});

test("a completed write requires reviewing the new version", () => {
  const gate = verifiedGate();
  gate.beginDecision("plan-v1");
  assert.equal(gate.acceptPlan(gate.beginRefresh(), "plan-v2"), true);
  assert.equal(gate.beginDecision("plan-v1"), false);
  assert.equal(gate.beginDecision("plan-v2"), true);
});

test("a stale conflict and failed follow-up refresh keep writes blocked", () => {
  const gate = verifiedGate();
  gate.beginDecision("plan-v1");
  const refresh = gate.beginRefresh();
  gate.invalidate();
  assert.equal(gate.acceptPlan(refresh, "plan-v2"), false);
  assert.equal(gate.canDecide("plan-v1"), false);
  assert.equal(gate.canDecide("plan-v2"), false);
});

test("an older response cannot replace a newer verified plan", () => {
  const gate = verifiedGate();
  const older = gate.beginRefresh();
  const newer = gate.beginRefresh();
  assert.equal(gate.acceptPlan(newer, "plan-v3"), true);
  assert.equal(gate.acceptPlan(older, "plan-v2"), false);
  assert.equal(gate.canDecide("plan-v3"), true);
  assert.equal(gate.canDecide("plan-v2"), false);
});

test("a response captured before a write cannot re-enable another write", () => {
  const gate = new DecisionGate();
  const refresh = gate.beginRefresh();
  gate.acceptPlan(refresh, "plan-v1");
  gate.beginDecision("plan-v1");
  assert.equal(gate.acceptPlan(refresh, "plan-v1"), false);
  assert.equal(gate.beginDecision("plan-v1"), false);
});

for (const version of [undefined, null, "", "  ", 3, {}, []]) {
  test(`invalid plan version ${JSON.stringify(version)} does not permit writes`, () => {
    const gate = verifiedGate();
    assert.equal(gate.acceptPlan(gate.beginRefresh(), version), false);
    assert.equal(gate.canDecide("plan-v1"), false);
  });
}
