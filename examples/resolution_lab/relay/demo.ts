/** Quickstart with a portable request and two independent MCP sessions. */
import { mkdtemp, readFile, writeFile, rm } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";
import assert from "node:assert/strict";
import { withDesk, prepare, operation } from "./client.ts";

const folder = await mkdtemp(join(tmpdir(), "relay-example-"));
const db = join(folder, "desk.sqlite");
const file = join(folder, "pending.json");
try {
  await withDesk(db, "fern", async (desk) => {
    const view = await desk.read("T-10");
    const request = prepare("handoff-1", view, "equipment");
    console.log(
      "1 • Captured",
      view.item,
      view.version,
      view.articles.map((a) => a.id),
    );
    await writeFile(file, JSON.stringify(request), { flag: "wx" });
    // Commit the operation. Deliberately drop the reply in this example.
    await desk.propose(request);
  });
  await withDesk(db, "fern", async (desk) => {
    const retry = operation.parse(JSON.parse(await readFile(file, "utf8")));
    const response = await desk.propose(retry);
    assert.equal(response.replayed, true);
    assert.equal(response.units, 0);
    console.log("2 • Reopened the server and replayed", response);
    const conflict = await desk.propose({ ...retry, choice: "finance" });
    assert.equal(conflict.status, "conflict");
    console.log("3 • Reused key with different choice", conflict.status);
    const usage = await desk.usage();
    assert.deepEqual(usage, { proposals: 1, units: 1 });
    console.log("4 • Original action billed once in simulated units", usage);
  });
} finally {
  await rm(folder, { recursive: true, force: true });
}
