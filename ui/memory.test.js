import test from "node:test"
import assert from "node:assert/strict"
import { ago, metrics, ranking, trend } from "./src/memory.js"

const now = new Date(2026, 0, 20, 12), rec = (key, group, date, more) => ({ key, group, kind: group, date, title: key, ...more })
const nodes = [{ key: "project:a", group: "hub", kind: "project" }, rec("a:e1", "verdict", "2026-01-01", { score: 8 }), rec("a:e2", "verdict", "2026-01-13", { felt: 2 }), rec("a:e3", "verdict", "2026-01-14", { score: 0 }), rec("a:l1", "lesson", "2026-01-20", { core: "x", helped: 1, misled: 1 }), rec("a:l2", "lesson", "2026-01-20")]  // the server counts the results, see worth.results

test("metrics", () => {
  const m = metrics(nodes, now)
  assert.equal(m.total, 5); assert.equal(m.week, 3)  // the 14th to the 20th; the 13th is the eighth day
  assert.deepEqual([m.given, m.givenN, m.read, m.readN], [4, 2, 2, 1])  // a score of 0 counts; what an agent read stays apart
  assert.deepEqual([m.helped, m.misled, m.lessons, m.waiting, m.core], [1, 1, 2, 1, 1])
  const none = metrics([], now); assert.equal(none.given, null); assert.equal(none.total, 0)
})
test("ranking", () => {
  const { ranked, waiting } = ranking([...nodes.slice(0, -1), rec("a:l2", "lesson", "2026-01-20", { helped: 2, misled: 0 }), rec("a:l3", "lesson", "2026-01-02")])
  assert.deepEqual(ranked.map(x => [x.node.key, x.helped, x.misled, x.trust]), [["a:l2", 2, 0, 1.25], ["a:l1", 1, 1, 1]]); assert.deepEqual(waiting.map(n => n.key), ["a:l3"])
})
test("trend", () => { const t = trend(nodes); assert.deepEqual(t.map(v => v.mark), [8, 2, 0]); assert.deepEqual(t.map(v => v.given), [true, false, true]); assert.equal(t[2].avg, 10 / 3) })
test("ago", () => { const at = new Date(2026, 0, 20, 11, 30).toISOString(); assert.equal(ago({ date: "2026-01-20", at }, now), "30 min ago"); assert.equal(ago({ date: "2026-01-19" }, now), "yesterday"); assert.equal(ago({ date: "2025-12-01", at }, now), "2025-12-01") })
