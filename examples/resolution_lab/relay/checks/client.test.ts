import assert from "node:assert/strict";
import test from "node:test";
import { join } from "node:path";
import { mkdtemp, rm } from "node:fs/promises";
import { tmpdir } from "node:os";
import { operation, prepare, withDesk } from "../client.ts";

const sample = {
  item: "T-10",
  action: "abc",
  snapshot: "0".repeat(64),
  choice: "equipment",
};
test("strict request round trip", () =>
  assert.deepEqual(
    operation.parse(JSON.parse(JSON.stringify(sample))),
    sample,
  ));
test("extra properties stay out of the tools", () => {
  assert.throws(() => operation.parse({ ...sample, profile: "kel" }));
});
test("invalid key, item, digest or choice", () => {
  for (const changes of [
    { item: "T-" },
    { snapshot: "g".repeat(64) },
    { choice: "cat1" },
    { action: "x".repeat(49) },
  ])
    assert.throws(() => operation.parse({ ...sample, ...changes }));
});
test("stdio exercises real tools, isolation, abstention, replay and metering", async () => {
  const folder = await mkdtemp(join(tmpdir(), "relay-check-"));
  const db = join(folder, "desk.sqlite");
  try {
    const saved = await withDesk(db, "fern", async (desk) => {
      await assert.rejects(desk.read("T-12"), /rejected/);
      const reading = await desk.read("T-10");
      const uncertain = await desk.read("T-13");
      assert.deepEqual(uncertain.articles, []);
      assert.equal(
        (await desk.propose(prepare("ambiguous", uncertain, "ask"))).status,
        "clarify",
      );
      assert.equal((await desk.propose(sample)).status, "stale");
      assert.equal(
        (await desk.propose(prepare("later", reading, "applications"))).status,
        "unsupported",
      );
      assert.equal((await desk.usage()).units, 0);
      const request = prepare("deliver", reading, "equipment");
      const stored = await desk.propose(request);
      assert.equal(stored.units, 1);
      assert.equal(stored.reference, "K-01");
      return request;
    });
    await withDesk(db, "kel", async (desk) => {
      assert.equal((await desk.propose(saved)).status, "stale");
      assert.equal((await desk.usage()).proposals, 0);
    });
    await withDesk(db, "fern", async (desk) => {
      assert.equal((await desk.propose(saved)).replayed, true);
      assert.equal(
        (await desk.propose({ ...saved, choice: "finance" })).status,
        "conflict",
      );
      assert.deepEqual(await desk.usage(), { proposals: 1, units: 1 });
    });
  } finally {
    await rm(folder, { recursive: true, force: true });
  }
});
