// Where each mark sits. Projects get their own place; what is on the map stays put, and only new marks move
import { forceSimulation, forceLink, forceManyBody, forceCollide, forceX, forceY } from "d3-force"

const isPart = (p) => p.n.kind === "part"
const placeOf = (n) => (n.kind === "general" ? "general" : n.project)

export function makeLayout() {
  const at = new Map() // key: mark
  const homes = new Map() // project: its place, { x, y, R }
  let simulation = null

  function findHome(name, count) {
    if (homes.has(name)) return homes.get(name)
    const R = name === "general" ? 34 : 48 + 20 * Math.sqrt(count)
    const isTaken = (spot) => [...homes.values()].some((o) => Math.hypot(o.x - spot.x, o.y - spot.y) < o.R + R + 14)
    let home = { x: 0, y: 0, R } // what all projects share sits in the middle, the biggest projects next to it
    // a spiral outwards, wider than high like the screen, to the first place that is free
    for (let t = 0; isTaken(home); t += 0.15) home = { x: Math.cos(t) * t * 17, y: Math.sin(t) * t * 10, R }
    homes.set(name, home)
    return home
  }

  function findHomes(nodes) {
    const count = {}
    for (const n of nodes) count[placeOf(n)] = (count[placeOf(n)] || 0) + 1
    const generalFirst = (a, b) => (b[0] === "general") - (a[0] === "general") || b[1] - a[1]
    for (const [name, marks] of Object.entries(count).sort(generalFirst)) findHome(name, marks)
  }

  /** Returns true when something new has to settle; call tick() until it says false */
  function update(nodes, links, near) {
    const isFirst = !at.size
    const drawn = nodes.filter((n) => n.kind !== "project")
    const keep = new Set(drawn.map((n) => n.key))
    for (const key of at.keys()) if (!keep.has(key)) at.delete(key)
    findHomes(drawn)
    let added = 0
    for (const n of [...drawn].sort((a, b) => (b.kind === "part") - (a.kind === "part"))) {
      const own = near.get(n.key).filter((x) => x.real).length
      const r = n.group === "hub" ? 5 : 5 + Math.min(9, Math.sqrt(own) * 1.9)
      const old = at.get(n.key)
      if (old) {
        Object.assign(old, { n, r, fx: old.x, fy: old.y })
        continue
      }
      const h = homes.get(placeOf(n))
      const beside = isFirst
        ? null
        : near
            .get(n.key)
            .map((x) => at.get(x.node.key))
            .find((p) => p && p.n.project === n.project)
      const angle = added * 2.4
      const distance = beside ? 14 : 10 * Math.sqrt(added % 60)
      const start = beside || h
      const x = start.x + Math.cos(angle) * distance
      const y = start.y + Math.sin(angle) * distance
      at.set(n.key, { key: n.key, n, r, h, x, y, born: isFirst ? 0 : performance.now() })
      added++
    }
    if (!added) return false
    simulation = simulate([...at.values()], links, isFirst)
    if (!isFirst) return true
    while (tick());
    return false
  }

  function simulate(marks, links, isFirst) {
    const springs = links
      .map(([a, rel, b]) => ({ source: at.get(a), target: at.get(b), isPart: rel === "PART_OF" }))
      .filter((l) => l.source && l.target && l.source.h === l.target.h)
    const pull = forceLink(springs)
      .distance((l) => (l.isPart ? 58 : 46))
      .strength((l) => (l.isPart ? 0.28 : 0.12))
    const push = forceManyBody()
      .strength((p) => (isPart(p) ? -170 : -46))
      .distanceMax(240)
    return forceSimulation(marks)
      .stop()
      .alphaDecay(isFirst ? 0.015 : 0.035)
      .velocityDecay(0.45)
      .force("link", pull)
      .force("push", push)
      .force("apart", forceCollide((p) => p.r + (isPart(p) ? 25 : 5)).strength(0.9))
      .force("x", forceX((p) => p.h.x).strength(0.055))
      .force("y", forceY((p) => p.h.y).strength(0.075))
  }

  function tick() {
    if (!simulation) return false
    simulation.tick()
    if (simulation.alpha() > simulation.alphaMin()) return true
    for (const p of at.values()) p.fx = p.fy = null
    simulation = null
    return false
  }

  return { at, update, tick }
}
