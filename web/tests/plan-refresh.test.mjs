import assert from "node:assert/strict";
import test from "node:test";
import { DecisionGate } from "../src/decision-gate.ts";
import { createPlanRefresh } from "../src/plan-refresh.ts";

function deferred() {
  let resolve;
  let reject;
  const promise = new Promise((ok, fail) => { resolve = ok; reject = fail; });
  return { promise, resolve, reject };
}

test("concurrent readers wait for the same actual refresh", async () => {
  const request = deferred();
  let calls = 0;
  const load = createPlanRefresh(() => { calls += 1; return request.promise; });
  const first = load();
  const second = load();
  assert.equal(first, second);
  assert.equal(calls, 1);
  let resolved = false;
  second.then(() => { resolved = true; });
  await Promise.resolve();
  assert.equal(resolved, false);
  request.resolve();
  await second;
  assert.equal(resolved, true);
});

test("all waiting readers receive the refresh failure and a retry is possible", async () => {
  const failure = new Error("Unavailable inventory");
  let calls = 0;
  const load = createPlanRefresh(async () => {
    calls += 1;
    if (calls === 1) throw failure;
  });
  const first = load();
  const second = load();
  await Promise.all([assert.rejects(first, failure), assert.rejects(second, failure)]);
  await load();
  assert.equal(calls, 2);
});

test("a post-write refresh waits for the old read and then requests new data", async () => {
  const old = deferred();
  const fresh = deferred();
  const announcements = [];
  const load = createPlanRefresh((announce) => {
    announcements.push(announce);
    return announcements.length === 1 ? old.promise : fresh.promise;
  });
  const before = load();
  const after = load(true, true);
  assert.notEqual(before, after);
  assert.equal(announcements.length, 1);
  old.resolve();
  await before;
  await Promise.resolve();
  assert.deepEqual(announcements, [false, true]);
  let resolved = false;
  after.then(() => { resolved = true; });
  await Promise.resolve();
  assert.equal(resolved, false);
  fresh.resolve();
  await after;
  assert.equal(resolved, true);
});

test("a failed earlier read cannot prevent a post-write refresh", async () => {
  const old = deferred();
  let calls = 0;
  const load = createPlanRefresh(() => {
    calls += 1;
    return calls === 1 ? old.promise : Promise.resolve();
  });
  const before = load();
  const after = load(false, true);
  old.reject(new Error("Old request timed out"));
  await assert.rejects(before, /timed out/);
  await after;
  assert.equal(calls, 2);
});

test("a failed post-write read is surfaced instead of the earlier success", async () => {
  const old = deferred();
  let calls = 0;
  const load = createPlanRefresh(() => {
    calls += 1;
    return calls === 1 ? old.promise : Promise.reject(new Error("Fresh read failed"));
  });
  const before = load();
  const after = load(false, true);
  old.resolve();
  await before;
  await assert.rejects(after, /Fresh read failed/);
  assert.equal(calls, 2);
});

test("post-write refresh starts immediately when no read is in flight", async () => {
  let calls = 0;
  const load = createPlanRefresh(async () => { calls += 1; });
  await load(false, true);
  assert.equal(calls, 1);
});

test("concurrent post-write callers share one fresh read and its failure", async () => {
  const old = deferred();
  const fresh = deferred();
  let calls = 0;
  const load = createPlanRefresh(() => {
    calls += 1;
    return calls === 1 ? old.promise : fresh.promise;
  });
  const before = load();
  const first = load(false, true);
  const second = load(false, true);
  const firstFailure = assert.rejects(first, /Fresh read failed/);
  const secondFailure = assert.rejects(second, /Fresh read failed/);
  old.resolve();
  await before;
  await Promise.resolve();
  assert.equal(calls, 2);
  fresh.reject(new Error("Fresh read failed"));
  await Promise.all([firstFailure, secondFailure]);
  assert.equal(calls, 2);
});

test("a later write requires another read after an earlier post-write read", async () => {
  const requests = [deferred(), deferred(), deferred()];
  let calls = 0;
  const load = createPlanRefresh(() => requests[calls++].promise);
  const before = load();
  const firstWrite = load(false, true);
  requests[0].resolve();
  await before;
  await Promise.resolve();
  assert.equal(calls, 2);
  const laterWrite = load(false, true);
  requests[1].resolve();
  await firstWrite;
  await Promise.resolve();
  assert.equal(calls, 3);
  requests[2].resolve();
  await laterWrite;
});

test("a write during remaining view work stays blocked until the next plan read", async () => {
  const gate = new DecisionGate();
  const view = deferred();
  const freshPlan = deferred();
  const freshReadStarted = deferred();
  let calls = 0;
  const load = createPlanRefresh(async () => {
    const revision = gate.beginRefresh();
    calls += 1;
    if (calls === 1) {
      assert.equal(gate.acceptPlan(revision, "plan-v1"), true);
      await view.promise;
    } else {
      freshReadStarted.resolve();
      await freshPlan.promise;
      assert.equal(gate.acceptPlan(revision, "plan-v2"), true);
    }
  });
  const initial = load();
  assert.equal(gate.beginDecision("plan-v1"), true);
  const afterWrite = load(false, true);
  assert.equal(gate.canDecide("plan-v1"), false);
  view.resolve();
  await initial;
  await freshReadStarted.promise;
  assert.equal(gate.canDecide("plan-v1"), false);
  assert.equal(gate.canDecide("plan-v2"), false);
  freshPlan.resolve();
  await afterWrite;
  assert.equal(gate.canDecide("plan-v1"), false);
  assert.equal(gate.beginDecision("plan-v2"), true);
});
