import test from "node:test"
import assert from "node:assert/strict"
import { ago, choices, complaints, marked, metrics, perDay, pieces, results, trend } from "./src/memory.js"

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
test("a score that is not the user's counts for nothing", () => {
  const n = rec("a:e9", "verdict", "2026-01-20", { unsaid: 7 })
  assert.equal(marked(n), "7 of 10, but not your words")
  assert.equal(metrics([n], new Date(2026, 0, 20)).givenN, 0)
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
    choices: [
      { ...c, key: "1", choosing: "Build all", verdict: "a:e2", was: "bad", why: "no test first" },
      { ...c, key: "2", choosing: "Cut it", verdict: "a:e2" },
      { ...c, key: "3", project: "b", choosing: "Go", shown: [] },
    ],
  }
  const x = choices(g, "a", by)
  assert.deepEqual([x.sessions, x.recalled, x.asked, x.good, x.bad, x.list.length], [2, 1, 1, 0, 1, 2]) // the work went right, yet only what the user called good counts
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
  assert.deepEqual(
    choices(g, "", by, ["test"]).list.map((c) => c.key),
    ["1"],
  ) // found by the user's reason too
  assert.equal(choices({ nodes: [] }).sessions, 0)
})
test("complaints", () => {
  const said = (...all) => all.map((words) => ({ words, part: "film", at: "2026-01-20T10:00:00+00:00" }))
  const g = {
    complaints: [
      { key: "a:p001", id: "p001", project: "a", said: said("too dark", "still dark"), claim: null, closed: null },
      { key: "a:p002", id: "p002", project: "a", said: said("too loud"), claim: { changed: "x" }, closed: null },
      { key: "b:p001", id: "p001", project: "b", said: said("cut off"), claim: { changed: "x" }, closed: { at: "" } },
      { key: "c:p001", id: "p001", project: "c", said: said("odd"), claim: { checked: true }, closed: null },
      { key: "c:p002", id: "p002", project: "c", said: said("slow"), claim: { checked: false }, closed: null },
    ],
  }
  const x = complaints(g)
  assert.deepEqual(
    x.all.map((c) => [c.state, c.times, c.last.words]),
    [
      ["open", 2, "still dark"],
      ["claimed", 1, "too loud"],
      ["closed", 1, "cut off"],
      ["checked", 1, "odd"],
      ["look", 1, "slow"],
    ],
  )
  assert.equal(x.left, 4) // a claim closes nothing
  assert.equal(complaints(g, "b").left, 0)
  const found = complaints(g, "", ["too", "dark"]) // also by how it was said first
  assert.deepEqual([found.list.map((c) => c.key), found.left], [["a:p001"], 4])
  assert.deepEqual(complaints({}).all, [])
})
test("marked", () => {
  assert.deepEqual([{ score: 0, felt: 9 }, { felt: 4 }, {}].map(marked), ["0 of 10", "~4 of 10", "no mark"])
})
test("where a choice stands", () => {
  const c = { project: "a", shown: [], choosing: "x", instead: "y" }
  const g = {
    choices: [
      { ...c, key: "1", verdict: "a:e1" },
      { ...c, key: "2", verdict: "a:e1", was: "good", took: "as planned" },
      { ...c, key: "3", closed: true, took: "the other way" },
      { ...c, key: "4" },
      { ...c, key: "5", was: "bad" }, // judged before the work was
    ],
  }
  const x = choices(g)
  assert.deepEqual(
    x.all.map((c) => c.state),
    ["judge", "good", "closed", "open", "bad"],
  )
  assert.deepEqual([x.told, x.planned, x.good, x.bad], [2, 1, 1, 1])
  assert.deepEqual(
    [choices(g, "", new Map(), ["nothing"]).all.length, choices(g, "", new Map(), ["nothing"]).list.length],
    [5, 0],
  ) // a search narrows the list, not the numbers
})
test("results", () => {
  assert.deepEqual(results({ helped: 2, misled: 0, ignored: ["a:e1"] }), ["ignored", "helped"])
  assert.deepEqual(results({ ignored: [] }), ["none"])
})
test("pieces", () => {
  const v = (n, part, project = "a") => ({
    key: `${project}:e${n}`,
    kind: "verdict",
    date: `2026-01-0${n}`,
    title: "t",
    part,
    project,
  })
  const found = pieces([
    v(3, "poster v4/v5"),
    v(1, "poster"),
    v(2, "poster v2"),
    v(4, "level 2"),
    v(5),
    v(6, "poster", "b"),
    rec("a:l1", "lesson", "2026-01-09"),
  ])
  assert.deepEqual(
    found.map((p) => [p.title, p.project, p.rounds.map((n) => n.key)]),
    [
      ["poster", "b", ["b:e6"]],
      ["t", "a", ["a:e5"]],
      ["level 2", "a", ["a:e4"]], // a number that is part of the name stays
      ["poster", "a", ["a:e1", "a:e2", "a:e3"]],
    ],
  )
})
test("perDay", () => {
  const days = perDay(nodes, now, 7)
  assert.deepEqual([days.length, days[0], days.at(-1)], [7, { day: "2026-01-14", n: 1 }, { day: "2026-01-20", n: 2 }])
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
