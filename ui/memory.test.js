import test from "node:test"
import assert from "node:assert/strict"
import { ago, choices, metrics, ranking, trend } from "./src/memory.js"

const now = new Date(2026, 0, 20, 12),
  rec = (key, group, date, more) => ({ key, group, kind: group, date, title: key, ...more })
const nodes = [
  { key: "project:a", group: "hub", kind: "project" },
  rec("a:e1", "verdict", "2026-01-01", { score: 8 }),
  rec("a:e2", "verdict", "2026-01-13", { felt: 2 }),
  rec("a:e3", "verdict", "2026-01-14", { score: 0 }),
  rec("a:l1", "lesson", "2026-01-20", { helped: 1, misled: 1 }),
  rec("a:l2", "lesson", "2026-01-20"),
] // the server counts the results, see worth.results

test("metrics", () => {
  const m = metrics(nodes, now)
  assert.equal(m.total, 5)
  assert.equal(m.week, 3) // the 14th to the 20th; the 13th is the eighth day
  assert.deepEqual([m.given, m.givenN, m.read, m.readN], [4, 2, 2, 1]) // a score of 0 counts; what an agent read stays apart
  assert.deepEqual([m.helped, m.misled, m.lessons, m.waiting], [1, 1, 2, 1])
  const none = metrics([], now)
  assert.equal(none.given, null)
  assert.equal(none.total, 0)
})
test("ranking", () => {
  const { ranked, waiting } = ranking([
    ...nodes.slice(0, -1),
    rec("a:l2", "lesson", "2026-01-20", { helped: 2, misled: 0 }),
    rec("a:l3", "lesson", "2026-01-02"),
  ])
  assert.deepEqual(
    ranked.map((x) => [x.node.key, x.helped, x.misled, x.trust]),
    [
      ["a:l2", 2, 0, 1.25],
      ["a:l1", 1, 1, 1],
    ],
  )
  assert.deepEqual(
    waiting.map((n) => n.key),
    ["a:l3"],
  )
})
test("choices", () => {
  const by = new Map([
      ["a:e1", { key: "a:e1", went: "wrong" }],
      ["a:e2", { key: "a:e2", went: "right", chose: "One page first" }],
    ]),
    c = { project: "a", instead: "wait", shown: ["a:e1", "a:gone"] }
  const g = {
    sessions: [
      { project: "a", asked: 2, recall: true },
      { project: "a", asked: 0, recall: false },
      { project: "b", asked: 1, recall: true },
    ],
    hooks: { a: 3, b: 2 },
    choices: [
      { ...c, key: "1", choosing: "Build all", verdict: "a:e2" },
      { ...c, key: "2", choosing: "Cut it", verdict: "a:e2" },
      { ...c, key: "3", project: "b", choosing: "Go", shown: [] },
    ],
  }
  const x = choices(g, "a", by)
  assert.deepEqual([x.sessions, x.recalled, x.asked, x.hooks, x.right, x.wrong, x.list.length], [2, 1, 1, 3, 1, 0, 2]) // one verdict that closes two choices counts once
  assert.equal(choices(g, "", by).hooks, 5)
  assert.deepEqual(
    x.list[0].cases.map((n) => n.key),
    ["a:e1"],
  )
  assert.equal(x.list[0].end.chose, "One page first")
  assert.equal(choices(g, "", by).list.length, 3)
  assert.deepEqual(
    choices(g, "", by, ["cut"]).list.map((c) => c.key),
    ["2"],
  )
  assert.equal(choices({ nodes: [] }).sessions, 0)
})
test("trend", () => {
  const t = trend(nodes)
  assert.deepEqual(
    t.map((v) => v.mark),
    [8, 2, 0],
  )
  assert.deepEqual(
    t.map((v) => v.given),
    [true, false, true],
  )
  assert.equal(t[2].avg, 10 / 3)
})
test("ago", () => {
  const at = new Date(2026, 0, 20, 11, 30).toISOString()
  assert.equal(ago({ date: "2026-01-20", at }, now), "30 min ago")
  assert.equal(ago({ date: "2026-01-19" }, now), "yesterday")
  assert.equal(ago({ date: "2025-12-01", at }, now), "2025-12-01")
})
