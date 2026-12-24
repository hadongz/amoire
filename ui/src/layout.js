// Where each mark sits. Projects get their own place; what is on the map stays put, and only new marks move
import { forceSimulation, forceLink, forceManyBody, forceCollide, forceX, forceY } from "d3-force"

export function makeLayout() {
  const at = new Map(), homes = new Map()
  let sim = null

  function home(name, count) {
    if (homes.has(name)) return homes.get(name)
    const R = name === "general" ? 34 : 48 + 20 * Math.sqrt(count)
    // what all projects share sits in the middle, the biggest projects next to it
    let h = { x: 0, y: 0, R }
    // a spiral outwards, wider than high like the screen, to the first place that is free
    for (let t = 0; [...homes.values()].some(o => Math.hypot(o.x - h.x, o.y - h.y) < o.R + R + 14); t += .15) h = { x: Math.cos(t) * t * 17, y: Math.sin(t) * t * 10, R }
    homes.set(name, h); return h
  }

  /** Returns true when something new has to settle; call tick() until it says false */
  function update(nodes, links, near) {
    const drawn = nodes.filter(n => n.kind !== "project"), first = !at.size, keep = new Set(drawn.map(n => n.key)), count = {}
    for (const k of at.keys()) if (!keep.has(k)) at.delete(k)
    const place = n => n.kind === "general" ? "general" : n.project
    for (const n of drawn) count[place(n)] = (count[place(n)] || 0) + 1
    for (const [name, c] of Object.entries(count).sort((a, b) => (b[0] === "general") - (a[0] === "general") || b[1] - a[1])) home(name, c)
    let fresh = 0
    const order = n => n.kind === "part" ? 0 : 1
    for (const n of [...drawn].sort((a, b) => order(a) - order(b))) {
      const own = near.get(n.key).filter(x => x.real).length, r = n.group === "hub" ? 5 : 5 + Math.min(9, Math.sqrt(own) * 1.9), old = at.get(n.key), h = homes.get(place(n))
      if (old) { old.n = n; old.r = r; old.fx = old.x; old.fy = old.y; continue }
      const by = first ? null : near.get(n.key).map(x => at.get(x.node.key)).find(p => p && p.n.project === n.project), a = fresh * 2.4, d = by ? 14 : 10 * Math.sqrt(fresh % 60)
      at.set(n.key, { key: n.key, n, r, h, x: (by || h).x + Math.cos(a) * d, y: (by || h).y + Math.sin(a) * d, born: first ? 0 : performance.now() }); fresh++
    }
    if (!fresh) return false
    const ps = [...at.values()], ls = links.map(([a, rel, b]) => ({ source: at.get(a), target: at.get(b), rel })).filter(l => l.source && l.target && l.source.h === l.target.h)
    sim = forceSimulation(ps).stop().alphaDecay(first ? .015 : .035).velocityDecay(.45)
      .force("link", forceLink(ls).distance(l => l.rel === "PART_OF" ? 58 : 46).strength(l => l.rel === "PART_OF" ? .28 : .12))
      .force("push", forceManyBody().strength(p => p.n.kind === "part" ? -170 : -46).distanceMax(240))
      .force("apart", forceCollide(p => p.r + (p.n.kind === "part" ? 25 : 5)).strength(.9))
      .force("x", forceX(p => p.h.x).strength(.055)).force("y", forceY(p => p.h.y).strength(.075))
    if (first) { while (tick()); return false }
    return true
  }
  function tick() {
    if (!sim) return false
    sim.tick()
    if (sim.alpha() > sim.alphaMin()) return true
    for (const p of at.values()) p.fx = p.fy = null
    sim = null; return false
  }
  return { at, update, tick }
}

/** The outline around a project's marks */
export function hull(ps) {
  const s = [...ps].sort((a, b) => a.x - b.x || a.y - b.y), turn = (o, a, b) => (a.x - o.x) * (b.y - o.y) - (a.y - o.y) * (b.x - o.x)
  if (s.length < 3) return s
  const half = list => { const h = []; for (const p of list) { while (h.length > 1 && turn(h.at(-2), h.at(-1), p) <= 0) h.pop(); h.push(p) } h.pop(); return h }
  return [...half(s), ...half([...s].reverse())]
}
