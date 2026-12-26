// Draws the map on a canvas. A mark is what layout.js keeps: { key, n (its node), r, h (its project's place), x, y, born }

const FACE = "system-ui, -apple-system, sans-serif"
const LONG_TITLE = 32
const GROW_MS = 450
const RING_MS = 5400 // how long the ring of a new mark sends out waves, one every WAVE_MS
const WAVE_MS = 1800
const CLOSE_UP = 1.7 // from this zoom on, every mark may show its name

/** view: { width, height, ratio, camera, ink, now, still, marks, links, near, hits, selected, hovered, fresh }.
 * Returns true as long as something moves by itself. */
export function paint(c, view) {
  const { width, height, ratio, camera, marks, near, hits } = view
  const focus = view.hovered || view.selected
  const close = focus && new Set([focus, ...(near.get(focus) || []).map((x) => x.node.key)])
  const isLit = (p) => (close ? close.has(p.key) : !hits || p.n.group === "hub" || hits.has(p.key))
  const scene = { ...view, focus, close, isLit }

  c.setTransform(ratio, 0, 0, ratio, 0, 0)
  c.clearRect(0, 0, width, height)
  c.setTransform(ratio * camera.k, 0, 0, ratio * camera.k, ratio * camera.x, ratio * camera.y)
  c.lineJoin = c.lineCap = "round"
  const names = paintProjects(c, scene)
  paintLinks(c, scene)
  const moves = [...marks].sort((a, b) => b.r - a.r).map((p) => paintMark(c, scene, p)) // biggest first
  c.setTransform(ratio, 0, 0, ratio, 0, 0)
  paintNames(c, scene, names)
  c.globalAlpha = 1
  return moves.some(Boolean)
}

/** The ground of each project. Returns where their names go: [name, x, y] */
function paintProjects(c, { marks, ink }) {
  const projects = new Map()
  for (const p of marks) {
    if (p.n.kind === "general") continue
    if (!projects.has(p.n.project)) projects.set(p.n.project, [])
    projects.get(p.n.project).push(p)
  }
  c.fillStyle = c.strokeStyle = ink.region
  c.lineWidth = 64
  return [...projects].map(([name, group]) => {
    const outline = hull(group)
    const corner = (i) => outline[i % outline.length]
    const middle = (i) => [(corner(i).x + corner(i + 1).x) / 2, (corner(i).y + corner(i + 1).y) / 2]
    c.beginPath()
    c.moveTo(...middle(0))
    for (let i = 1; i <= outline.length; i++) c.quadraticCurveTo(corner(i).x, corner(i).y, ...middle(i))
    if (outline.length === 1) c.lineTo(outline[0].x + 0.01, outline[0].y) // a line without length is not drawn
    c.closePath()
    c.fill()
    c.stroke()
    const xs = outline.map((p) => p.x)
    return [name, (Math.min(...xs) + Math.max(...xs)) / 2, Math.min(...outline.map((p) => p.y)) - 30]
  })
}

function paintLinks(c, { marks, links, camera, ink, hits, focus, isLit }) {
  const at = new Map(marks.map((p) => [p.key, p]))
  for (const [a, rel, b] of links) {
    const p = at.get(a)
    const q = at.get(b)
    if (!p || !q) continue
    const isPart = rel === "PART_OF"
    const isFar = p.h !== q.h
    const isOn = focus && (a === focus || b === focus)
    const isFaded = focus || (hits && !(isLit(p) && isLit(q)))
    c.globalAlpha = isOn ? 1 : isFaded ? 0.1 : isFar ? 0.5 : isPart ? 0.45 : 0.9
    c.strokeStyle = isOn && !isPart ? ink.ink : isFar ? ink.lesson : ink.link
    c.lineWidth = (isOn && !isPart ? 1.8 : 1) / camera.k
    c.setLineDash(rel === "GENERAL" ? [4 / camera.k, 5 / camera.k] : [])
    const bend = isPart ? 0 : 0.14
    c.beginPath()
    c.moveTo(p.x, p.y)
    c.quadraticCurveTo((p.x + q.x) / 2 + (q.y - p.y) * bend, (p.y + q.y) / 2 - (q.x - p.x) * bend, q.x, q.y)
    c.stroke()
  }
  c.setLineDash([])
}

/** Lessons are round, verdicts square, facts a triangle */
function tracePath(c, p, r) {
  c.beginPath()
  if (p.n.group === "verdict") c.roundRect(p.x - r * 0.88, p.y - r * 0.88, r * 1.76, r * 1.76, r * 0.38)
  else if (p.n.group === "fact") {
    c.moveTo(p.x, p.y - r * 1.1)
    c.lineTo(p.x + r * 1.05, p.y + r * 0.8)
    c.lineTo(p.x - r * 1.05, p.y + r * 0.8)
    c.closePath()
  } else c.arc(p.x, p.y, r, 0, 7)
}

/** Returns true if it still grows or sends out waves */
function paintMark(c, { camera, ink, now, still, selected, fresh, isLit }, p) {
  const age = p.born ? Math.max(0, now - p.born) : Infinity
  const grown = still || age > GROW_MS ? 1 : 1 - (1 - age / GROW_MS) ** 3
  const r = p.r * grown
  const colour = ink[p.n.group]
  c.globalAlpha = isLit(p) ? 1 : 0.16
  tracePath(c, p, r + 2)
  c.fillStyle = ink.region
  c.fill()
  tracePath(c, p, r)
  c.fillStyle = colour
  c.fill()
  if (p.key === selected) {
    c.strokeStyle = ink.ink
    c.lineWidth = 2.5 / Math.max(1, camera.k * 0.7)
    tracePath(c, p, r + 1)
    c.stroke()
  }
  if (!fresh.has(p.key)) return grown < 1
  c.strokeStyle = colour
  c.lineWidth = 2
  c.beginPath()
  c.arc(p.x, p.y, r + 9, 0, 7)
  c.stroke()
  if (still || age >= RING_MS) return grown < 1
  const wave = (age % WAVE_MS) / WAVE_MS
  c.globalAlpha *= 1 - wave
  c.beginPath()
  c.arc(p.x, p.y, r + 9 + wave * 38, 0, 7)
  c.stroke()
  return true
}

/** In screen pixels, the most important first; one that would cover another stays away */
function paintNames(c, { marks, camera, ink, fresh, focus, close, isLit }, projects) {
  c.textAlign = "center"
  c.textBaseline = "alphabetic"
  const taken = []
  const screenX = (x) => x * camera.k + camera.x
  const screenY = (y) => y * camera.k + camera.y
  function write(text, x, y, { font, colour, alpha, always }) {
    c.font = font
    const half = c.measureText(text).width / 2 + 4
    const box = { left: x - half, top: y - 14, right: x + half, bottom: y + 5 }
    const covers = (o) => box.left < o.right && box.right > o.left && box.top < o.bottom && box.bottom > o.top
    if (!always && taken.some(covers)) return
    taken.push(box)
    c.globalAlpha = alpha
    c.strokeStyle = ink.region
    c.lineWidth = 3.5
    if (!always) c.strokeText(text, x, y)
    c.fillStyle = colour
    c.fillText(text, x, y)
  }

  for (const [name, x, y] of projects)
    write(name, screenX(x), screenY(y) - 9, { font: `650 16px ${FACE}`, colour: ink.ink, alpha: 1, always: true })

  const rank = (p) =>
    (p.key === focus ? 10000 : 0) +
    (close?.has(p.key) && close.size < 16 ? 5000 : 0) +
    (fresh.has(p.key) ? 3000 : 0) +
    (p.n.kind === "part" || p.n.kind === "general" ? 2000 : 0) +
    p.r
  for (const p of [...marks].sort((a, b) => rank(b) - rank(a))) {
    if (rank(p) < 2000 && camera.k < CLOSE_UP) continue
    if (focus && !close.has(p.key) && p.n.kind !== "part") continue
    const title = p.n.title.length > LONG_TITLE ? p.n.title.slice(0, LONG_TITLE - 2) + "…" : p.n.title
    const isHub = p.n.group === "hub"
    write(title, screenX(p.x), screenY(p.y + p.r) + (fresh.has(p.key) ? 10 * camera.k : 0) + 15, {
      font: isHub ? `550 13px ${FACE}` : `450 12px ${FACE}`,
      colour: isHub ? ink.ink2 : ink.ink,
      alpha: isLit(p) ? 1 : 0.3,
    })
  }
}

/** The corners of the outline around a project's marks */
function hull(marks) {
  const sorted = [...marks].sort((a, b) => a.x - b.x || a.y - b.y)
  if (sorted.length < 3) return sorted
  const turn = (o, a, b) => (a.x - o.x) * (b.y - o.y) - (a.y - o.y) * (b.x - o.x)
  const half = (list) => {
    const out = []
    for (const p of list) {
      while (out.length > 1 && turn(out.at(-2), out.at(-1), p) <= 0) out.pop()
      out.push(p)
    }
    out.pop()
    return out
  }
  return [...half(sorted), ...half([...sorted].reverse())]
}
