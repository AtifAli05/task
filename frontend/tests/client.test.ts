import test from "node:test";
import assert from "node:assert/strict";
import { parseEvents, readEvidence, active } from "../lib/client";

test("SSE keeps split frames and discards heartbeats", () => {
  const a = parseEvents(': keepalive\n\nid: 1\ndata: {"seq":');
  assert.equal(a.events.length, 0);
  assert.deepEqual(parseEvents(a.rest + '1}\n\ndata: {"seq":2}\n\n').events, [
    { seq: 1 },
    { seq: 2 },
  ]);
  assert.equal(active("awaiting_review"), false);
});
test("evidence upload validates format and encoding", async () => {
  await assert.rejects(readEvidence(new File(["executable"], "read.exe")));
  await assert.rejects(
    readEvidence(new File([new Uint8Array([255])], "read.txt")),
  );
  const doc = await readEvidence(new File(["admin account log"], "audit.md"));
  assert.equal(doc.evidence, "admin account log");
});
