import test from "node:test"
import assert from "node:assert/strict"
import { projector } from "./src/camera.js"
import { FIELDS, dust } from "./src/galaxy.js"
import { makeLayout } from "./src/layout.js"
import { perProject } from "./src/memory.js"

/** An invented memory: so many records in each project, each on the one before it */
function memory(sizes) {
  const nodes = []
  const links = []
  for (const [project, size] of Object.entries(sizes)) {
    nodes.push({ key: `project:${project}`, group: "hub", kind: "project", project })
    nodes.push({ key: `part:${project}`, group: "hub", kind: "part", project })
    for (let i = 0; i < size; i++) {
      nodes.push({ key: `${project}:${i}`, group: i % 2 ? "lesson" : "verdict", kind: "x", project, went: "wrong" })
      links.push([`${project}:${i}`, "PART_OF", `part:${project}`])
      if (i) links.push([`${project}:${i}`, "ABOUT", `${project}:${i - 1}`])
    }
  }
  const near = new Map(nodes.map((n) => [n.key, []]))
  for (const [a, rel, b] of links) {
    near.get(a).push({ node: { key: b }, real: rel !== "PART_OF" })
    near.get(b).push({ node: { key: a }, real: rel !== "PART_OF" })
  }
  return [nodes, links, near]
}

/** Inside the cluster of its project, with a little room for what the others push out */
const isInside = (p) => Math.hypot(p.x - p.h.x, (p.y - p.h.y) / 0.42, p.z - p.h.z) < p.h.R * 1.25

test("the dust is a flat disc and the same on every visit", () => {
  const points = dust(500)
  assert.deepEqual(points, dust(500))
  for (let i = 0; i < points.length; i += FIELDS) {
    assert.ok(Math.hypot(points[i], points[i + 2]) < 1.3 && Math.abs(points[i + 1]) < 0.1)
    assert.ok(points[i + 3] > 0 && points[i + 3] <= 1)
  }
})
test("every memory has a place in the cluster of its project, none on top of another", () => {
  const layout = makeLayout()
  const [nodes, links, near] = memory({ big: 200, middle: 60, small: 1 })
  layout.update(nodes, links, near)
  assert.equal(layout.at.size, nodes.length - 3) // all but the projects themselves, whose names stand beside their cluster
  const marks = [...layout.at.values()]
  for (const p of marks) assert.ok(isInside(p), `${p.key} is outside`)
  const homes = [...layout.homes.values()]
  for (const a of homes)
    for (const b of homes)
      if (a !== b) assert.ok(Math.hypot(a.x - b.x, a.z - b.z) > 0.9 * (a.R + b.R), `${a.name} covers ${b.name}`)
  const places = new Set(marks.map((p) => [p.x, p.y, p.z].map((v) => v.toFixed(3)).join()))
  assert.equal(places.size, marks.length)
})
test("a new memory moves nothing that is there, and what is gone leaves", () => {
  const layout = makeLayout()
  layout.update(...memory({ a: 30, b: 10 }))
  const before = new Map([...layout.at].map(([key, p]) => [key, [p.x, p.y, p.z]]))
  layout.update(...memory({ a: 31, b: 10, c: 2 }))
  for (const [key, place] of before)
    assert.deepEqual([layout.at.get(key).x, layout.at.get(key).y, layout.at.get(key).z], place)
  assert.ok(layout.at.has("a:30") && layout.at.has("c:1"))
  layout.update(...memory({ a: 5 }))
  assert.equal(layout.at.size, 6)
})
test("the place looked at is in the middle of the picture", () => {
  const view = { yaw: 1, pitch: 0.4, zoom: 2, x: 0.3, y: -0.1, z: 0.2 }
  const spot = projector(view, { width: 800, height: 600, scale: 300 })(0.3, -0.1, 0.2, {})
  assert.deepEqual([spot.x, spot.y, spot.depth], [400, 300, 0])
})
test("counts beside the names", () => {
  const [nodes] = memory({ a: 4, b: 1 })
  assert.deepEqual(perProject(nodes, null).get("a"), { all: 4, found: 4, wrong: 4 })
  assert.deepEqual(perProject(nodes, new Set(["a:1"])).get("b"), { all: 1, found: 0, wrong: 1 })
})
test("a cluster is where it was on the last visit, unless it has outgrown its room", () => {
  const first = makeLayout()
  first.update(...memory({ a: 100, b: 20, c: 3 }))
  const places = Object.fromEntries([...first.homes].map(([name, { x, y, z, R }]) => [name, { x, y, z, R }]))
  const place = (layout, name) => [layout.homes.get(name).x, layout.homes.get(name).y, layout.homes.get(name).z]
  const next = makeLayout(places)
  next.update(...memory({ a: 104, b: 30, c: 4, d: 5 }))
  for (const name of ["a", "b", "c"]) assert.deepEqual(place(next, name), place(first, name))
  const grown = makeLayout(places)
  grown.update(...memory({ a: 100, b: 20, c: 90 }))
  assert.ok(grown.homes.get("c").R > places.c.R * 1.5)
  for (const p of grown.at.values()) assert.ok(isInside(p))
})
