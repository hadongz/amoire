// Where each memory sits in the galaxy. Every project is a cluster on the disc; what is there stays put, only new marks are placed

const FLAT = 0.42 // a cluster is this high for its width
const CORE = { x: 0, y: 0, z: 0, R: 0.1 } // the general lessons sit in the middle, for all projects
const MOST_STEPS = 140
const MOST_PAIRS = 5e7 // for a very big memory: fewer steps, so that the page opens in about a second

const isPart = (p) => p.n.kind === "part"
const between = (a, b) => Math.hypot(a.x - b.x, a.y - b.y, a.z - b.z)

/** An even spread of directions: the i-th step of a golden spiral */
function spiral(i, distance) {
  const y = 1 - 2 * ((i * 0.618034) % 1)
  const flat = Math.sqrt(1 - y * y)
  return { x: Math.cos(i * 2.4) * flat * distance, y: y * distance * FLAT, z: Math.sin(i * 2.4) * flat * distance }
}

const OUTGROWN = 1.5 // a region that needs this much more room than it had is placed anew

/** places: where the regions were on an earlier visit, { project: { x, y, z, R } } */
export function makeLayout(places = {}) {
  const at = new Map() // key: mark, { key, n (its node), r, h (its region), x, y, z, born }
  const homes = new Map() // project: its region, { name, x, y, z, R, middle }

  /** Free room on the disc for new clusters, the biggest first */
  function findHomes(nodes) {
    const count = new Map()
    for (const n of nodes) if (n.kind !== "general") count.set(n.project, (count.get(n.project) || 0) + 1)
    const total = nodes.length
    const added = [...count].filter(([name]) => !homes.has(name)).sort((a, b) => b[1] - a[1])
    const apart = (a, b) => Math.hypot(a.x - b.x, a.z - b.z) - a.R - b.R
    const room = (marks) => Math.max(0.1, 0.64 * Math.sqrt(marks / total))
    for (const [name, marks] of added) {
      const old = places[name]
      if (old && room(marks) < old.R * OUTGROWN) homes.set(name, { ...old, name })
    }
    for (const [name, marks] of added) {
      if (homes.has(name)) continue
      const R = room(marks)
      let best = null
      for (let i = 1; i < 900; i++) {
        const distance = Math.sqrt(i / 900) // an even spread over the disc
        const spot = { x: Math.cos(i * 2.4) * distance, y: 0, z: Math.sin(i * 2.4) * distance, R }
        const inside = Math.min(0, 1 - distance - R * 0.7)
        const free = Math.min(...[CORE, ...homes.values()].map((o) => apart(spot, o)), 0.12)
        const worth = inside + free - 0.05 * distance
        if (!best || worth > best.worth) best = { ...spot, name, worth }
      }
      homes.set(name, best)
    }
  }

  /** Puts new nodes in place, takes away what is gone */
  function update(nodes, links, near) {
    const isFirst = !at.size
    const drawn = nodes.filter((n) => n.kind !== "project")
    const keep = new Set(drawn.map((n) => n.key))
    for (const key of at.keys()) if (!keep.has(key)) at.delete(key)
    findHomes(drawn)
    const added = []
    for (const n of [...drawn].sort((a, b) => (b.kind === "part") - (a.kind === "part"))) {
      const own = near.get(n.key).filter((x) => x.real).length
      const r = n.kind === "general" ? 5 : n.group === "hub" ? 3 : 5 + Math.min(7, Math.sqrt(own) * 1.6)
      const old = at.get(n.key)
      if (old) {
        Object.assign(old, { n, r })
        continue
      }
      const home = homes.get(n.project)
      const beside = near.get(n.key).map((x) => at.get(x.node.key))
      const start = n.kind === "general" ? CORE : beside.find((p) => p && p.h === home) || home
      const step = n.kind === "general" ? spiral(0, 0) : spiral(added.length + 1, isPart({ n }) ? home.R * 0.6 : 0.09)
      const born = isFirst ? 0 : performance.now()
      const p = { key: n.key, n, r, h: home, x: start.x + step.x, y: start.y + step.y, z: start.z + step.z, born }
      at.set(n.key, p)
      if (home) added.push(p)
    }
    if (!added.length) return
    settle(added, links)
    for (const home of homes.values()) findMiddle(home)
  }

  /** Where the line from the name of a project ends: in the middle of its marks */
  function findMiddle(home) {
    const own = [...at.values()].filter((p) => p.h === home && p.n.group !== "hub")
    if (!own.length) return
    const mean = (axis) => own.reduce((sum, p) => sum + p[axis], 0) / own.length
    home.middle = { x: mean("x"), y: mean("y"), z: mean("z") }
  }

  /** Marks push each other away and links pull them together, inside their cluster. Only `added` move */
  function settle(added, links) {
    const moving = new Set(added)
    const regions = new Map()
    for (const p of at.values()) {
      if (!p.h) continue
      if (!regions.has(p.h)) regions.set(p.h, [])
      regions.get(p.h).push(p)
    }
    const springs = links
      .map(([a, rel, b]) => [at.get(a), at.get(b), rel === "PART_OF"])
      .filter(([a, b]) => a?.h && a.h === b?.h && (moving.has(a) || moving.has(b)))
    const pairs = [...regions.values()].reduce((sum, marks) => sum + marks.length ** 2 / 2, 0)
    const steps = Math.max(12, Math.min(MOST_STEPS, Math.floor(MOST_PAIRS / pairs)))
    const shift = (p, q, by) => {
      if (!moving.has(p)) return
      p.x += (p.x - q.x) * by
      p.y += (p.y - q.y) * by
      p.z += (p.z - q.z) * by
    }
    for (let step = 0; step < steps; step++) {
      const heat = 1 - step / steps
      for (const [home, marks] of regions) {
        const room = home.R * 1.7 * Math.cbrt(1 / marks.length) // what each mark has for itself
        for (let i = 0; i < marks.length; i++)
          for (let j = i + 1; j < marks.length; j++) {
            const reach = room * (isPart(marks[i]) && isPart(marks[j]) ? 2.4 : 1)
            const distance = between(marks[i], marks[j]) || 1e-3
            if (distance >= reach) continue
            const by = (0.32 * (reach - distance)) / distance
            shift(marks[i], marks[j], by)
            shift(marks[j], marks[i], by)
          }
      }
      for (const [a, b, toPart] of springs) {
        const distance = between(a, b) || 1e-3
        const wish = a.h.R * (toPart ? 0.32 : 0.4)
        if (distance <= wish) continue
        const by = (-0.12 * heat * (distance - wish)) / distance
        shift(a, b, by)
        shift(b, a, by)
      }
      for (const p of added) {
        const far = Math.hypot(p.x - p.h.x, (p.y - p.h.y) / FLAT, p.z - p.h.z)
        if (far > p.h.R) shift(p, p.h, -0.5 * (1 - p.h.R / far))
      }
    }
  }

  return { at, homes, update }
}
