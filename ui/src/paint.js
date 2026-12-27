// Draws the galaxy on a canvas: memories as marks, faint dust behind them, and links only for what is looked at.
// A mark is what layout.js keeps: { key, n (its node), r, h (its region), x, y, z, born }

import { projector } from "./camera.js"
import { FIELDS, STAR_FIELDS, stars } from "./galaxy.js"
import { isToday, tone } from "./memory.js"

const FACE = "'Plus Jakarta Sans', system-ui, sans-serif"
const LONG_TITLE = 34
const GROW_MS = 450
const WAVES_MS = 4500 // a new mark sends out three waves
const WAVE_MS = 1500
const TRAVEL_MS = 1700 // a signal along a link
const CLOSE_UP = 2.2 // from this zoom on, every mark may show its name
const LEVELS = 5 // of brightness: points of one level are drawn together, which is much faster

const DUST = 0.5 // the brightest dust: always weaker than a memory
const STAR_AREA = 3000 // one background star for so many pixels of the sky: to be noticed, not counted
const STAR = [0.3, 0.8] // the faintest and brightest background star
const SKY = stars(1200) // enough for a sky of 4 million pixels

export function makePainter(dust) {
  const halos = new Map()

  /** scene: { width, height, scale, ratio, view, ink, now, still, marks, links, near, lit, selected, hovered, fresh,
   * region (the project to light up) }. Returns true while something moves by itself */
  function paint(c, scene) {
    const { width, height, ratio, view, marks, near, lit } = scene
    const project = projector(view, scene)
    const spot = {}
    const focus = scene.hovered || scene.selected
    const close = focus && new Set([focus, ...(near.get(focus) || []).map((x) => x.node.key)])
    const isLit = (p) => (close ? close.has(p.key) : lit(p.n))
    for (const p of marks) {
      project(p.x, p.y, p.z, spot)
      Object.assign(p, { sx: spot.x, sy: spot.y, depth: spot.depth })
      p.sr = p.r * spot.s * markScale(scene)
    }
    const full = { ...scene, project, focus, close, isLit }
    c.setTransform(ratio, 0, 0, ratio, 0, 0)
    c.globalAlpha = 1
    c.clearRect(0, 0, width, height)
    c.lineCap = c.lineJoin = "round"
    paintStars(c, full)
    paintDust(c, full)
    const signals = paintLinks(c, full)
    let moves = signals
    for (const p of [...marks].sort((a, b) => a.depth - b.depth)) moves = paintMark(c, full, p) || moves
    paintNames(c, full)
    c.globalAlpha = 1
    return moves
  }

  /** Small and grey, so that no star passes for a memory. They step back like the dust */
  function paintStars(c, { ink, focus, region, width, height }) {
    const count = Math.min(SKY.length / STAR_FIELDS, Math.round((width * height) / STAR_AREA))
    c.fillStyle = ink.ink2
    for (let i = 0; i < count * STAR_FIELDS; i += STAR_FIELDS) {
      const bright = SKY[i + 2]
      c.globalAlpha = (STAR[0] + (STAR[1] - STAR[0]) * bright) * (focus || region ? 0.5 : 1)
      const size = bright > 0.7 ? 2 : 1.3
      c.fillRect(SKY[i] * width, SKY[i + 1] * height, size, size)
    }
    c.globalAlpha = 1
  }

  /** Points of one brightness together. It steps back as soon as something is looked at */
  function paintDust(c, { ink, project, focus, region, width, height }) {
    const spot = {}
    const strength = focus || region ? DUST * 0.45 : DUST
    c.fillStyle = ink.sky
    for (let level = 0; level < LEVELS; level++) {
      c.globalAlpha = (strength * (level + 1)) / LEVELS
      for (let i = 0; i < dust.length; i += FIELDS) {
        if (Math.min(LEVELS - 1, Math.floor(dust[i + 3] * LEVELS)) !== level) continue
        project(dust[i], dust[i + 1], dust[i + 2], spot)
        if (spot.x > 0 && spot.y > 0 && spot.x < width && spot.y < height) c.fillRect(spot.x, spot.y, 1.3, 1.3)
      }
    }
  }

  /** A soft light, drawn once for each colour */
  function halo(colour) {
    if (halos.has(colour)) return halos.get(colour)
    const canvas = document.createElement("canvas")
    canvas.width = canvas.height = 96
    const c = canvas.getContext("2d")
    const light = c.createRadialGradient(48, 48, 0, 48, 48, 48)
    light.addColorStop(0, colour)
    light.addColorStop(0.25, colour + "66")
    light.addColorStop(1, colour + "00")
    c.fillStyle = light
    c.fillRect(0, 0, 96, 96)
    halos.set(colour, canvas)
    return canvas
  }

  /** Returns true if it still grows or sends out waves */
  function paintMark(c, { view, ink, now, today, still, selected, hovered, fresh, isLit }, p) {
    const age = p.born ? Math.max(0, now - p.born) : Infinity
    const grown = still || age > GROW_MS ? 1 : 1 - (1 - age / GROW_MS) ** 3
    const r = p.sr * grown
    const colour = ink[tone(p.n)]
    const isOn = isLit(p)
    if (p.n.kind === "general") return paintMiddle(c, ink, p, isOn, p.key === hovered)
    const strength = isOn ? 0.72 + 0.28 * Math.min(1, Math.max(0, p.depth * 1.4 + 0.5)) : 0.13 // farther away is dimmer
    if (isOn && isToday(p.n, today)) {
      c.globalAlpha = 0.5
      c.drawImage(halo(colour), p.sx - r * 3, p.sy - r * 3, r * 6, r * 6)
    }
    c.globalAlpha = 1
    traceShape(c, p.n, p.sx, p.sy, r + 1.5)
    c.fillStyle = ink.ground // a dark rim keeps marks apart
    if (isOn) c.fill()
    c.globalAlpha = strength
    fillShape(c, p.n, p.sx, p.sy, r, colour, ink.ground)
    if (p.key === selected || p.key === hovered) {
      c.globalAlpha = 1
      c.strokeStyle = ink.ink
      c.lineWidth = 1.5
      c.beginPath()
      c.arc(p.sx, p.sy, r + 7, 0, 7)
      c.stroke()
    }
    if (!fresh.has(p.key)) return grown < 1
    c.globalAlpha = 1
    c.strokeStyle = colour
    c.lineWidth = 1.5
    c.beginPath()
    c.arc(p.sx, p.sy, r + 7, 0, 7)
    c.stroke()
    if (still || age >= WAVES_MS) return grown < 1
    const wave = (age % WAVE_MS) / WAVE_MS
    c.globalAlpha = 1 - wave
    c.beginPath()
    c.arc(p.sx, p.sy, r + 7 + wave * 44, 0, 7)
    c.stroke()
    return true
  }

  return paint
}

/** Where the general lessons of all projects meet: a ring, because it is a place and not a memory */
function paintMiddle(c, ink, p, isOn, isHovered) {
  c.globalAlpha = isOn ? 1 : 0.3
  c.fillStyle = ink.ground
  c.strokeStyle = isHovered ? ink.ink : ink.lesson
  c.lineWidth = 2
  c.beginPath()
  c.arc(p.sx, p.sy, p.sr + 2, 0, 7)
  c.fill()
  c.stroke()
  return false
}

/** Smaller on a small screen and when there are many, bigger from close by */
const markScale = ({ scale, view, marks }) =>
  Math.min(1.5, (0.42 + scale / 900) * view.zoom ** 0.6 * Math.max(0.6, Math.min(1, Math.sqrt(230 / marks.length))))

/** Lessons are round, facts a triangle, a verdict is a square: full when it went right, a cross when it went wrong */
function traceShape(c, n, x, y, r) {
  c.beginPath()
  if (n.group === "verdict") c.rect(x - r * 0.88, y - r * 0.88, r * 1.76, r * 1.76)
  else if (n.group === "fact") {
    c.moveTo(x, y - r * 1.1)
    c.lineTo(x + r * 1.05, y + r * 0.8)
    c.lineTo(x - r * 1.05, y + r * 0.8)
    c.closePath()
  } else c.arc(x, y, r, 0, 7)
}

function fillShape(c, n, x, y, r, colour, ground) {
  c.fillStyle = c.strokeStyle = colour
  if (n.group === "verdict" && n.went === "wrong") {
    const a = r * 0.78
    c.lineCap = "butt"
    c.lineWidth = r * 0.62
    c.beginPath()
    c.moveTo(x - a, y - a)
    c.lineTo(x + a, y + a)
    c.moveTo(x + a, y - a)
    c.lineTo(x - a, y + a)
    c.stroke()
    c.lineCap = "round"
    return
  }
  traceShape(c, n, x, y, r)
  c.fill()
  if (n.group !== "verdict" || n.went === "right") return
  c.fillStyle = ground // neither right nor wrong: hollow
  traceShape(c, n, x, y, r * 0.5)
  c.fill()
}

/** At rest a hint of what belongs together inside a project, and thin what joins projects: a lesson that rests on a verdict
 * elsewhere, and the general lessons with the middle. All links of a memory once it is looked at. Between projects they rise. Returns true while signals travel */
function paintLinks(c, scene) {
  const { marks, links, ink, project, focus, isLit, now, still, isMoving } = scene
  const at = new Map(marks.map((p) => [p.key, p]))
  const spot = {}
  const kinds = { quiet: [], far: [], general: [], part: [], on: [] }
  for (const [a, rel, b] of links) {
    const p = at.get(a)
    const q = at.get(b)
    if (!p || !q) continue
    const isOn = focus && (a === focus || b === focus)
    if (focus ? !isOn : !isLit(p) || !isLit(q)) continue
    const rise = p.h === q.h ? 0 : 0.22 * Math.hypot(p.x - q.x, p.z - q.z)
    project((p.x + q.x) / 2, (p.y + q.y) / 2 + rise, (p.z + q.z) / 2, spot)
    const link = { p, q, x: spot.x, y: spot.y }
    if (rel === "GENERAL" && !(isOn && focus !== "general")) kinds.general.push(link)
    else if (isOn) kinds[rel === "PART_OF" ? "part" : "on"].push(link)
    else kinds[p.h === q.h ? "quiet" : "far"].push(link)
  }
  const draw = (some, colour, alpha, wide) => {
    c.globalAlpha = alpha
    c.strokeStyle = colour
    c.lineWidth = wide
    c.beginPath()
    for (const { p, q, x, y } of some) {
      c.moveTo(p.sx, p.sy)
      c.quadraticCurveTo(x, y, q.sx, q.sy)
    }
    c.stroke()
  }
  draw(kinds.quiet, ink.quiet, 0.2, 0.8)
  draw(kinds.far, ink.quiet, 0.17, 0.8)
  draw(kinds.general, ink.lesson, focus ? 0.9 : 0.5, 0.9)
  draw(kinds.part, ink.quiet, 0.5, 0.8)
  draw(kinds.on, ink.ink, 0.95, 1.5)
  if (still || !isMoving || !focus || !kinds.on.length) return false
  c.fillStyle = ink.ink
  c.globalAlpha = 1
  kinds.on.forEach(({ p, q, x, y }, i) => {
    const t = (now / TRAVEL_MS + i * 0.37) % 1
    const u = 1 - t
    c.beginPath()
    c.arc(u * u * p.sx + 2 * u * t * x + t * t * q.sx, u * u * p.sy + 2 * u * t * y + t * t * q.sy, 2.6, 0, 7)
    c.fill()
  })
  return true
}

/** The most important first; one that would cover another stays away */
function paintNames(c, { marks, view, ink, fresh, focus, close, region, isLit, width }) {
  c.textAlign = "center"
  c.textBaseline = "alphabetic"
  const taken = []
  const isNamed = (p) => p.n.kind === "part" && region && p.n.project === region
  const rank = (p) =>
    (p.key === focus ? 10000 : 0) +
    (close?.has(p.key) && close.size < 16 ? 5000 : 0) +
    (fresh.has(p.key) ? 3000 : 0) +
    (isNamed(p) || (p.n.kind === "general" && !close) ? 2000 : 0) +
    p.r
  for (const p of [...marks].sort((a, b) => rank(b) - rank(a))) {
    if (rank(p) < 2000 && (view.zoom < CLOSE_UP || !isLit(p))) continue
    if (focus && !close.has(p.key)) continue
    if (p.sx < 0 || p.sx > width) continue
    const title = p.n.title.length > LONG_TITLE ? p.n.title.slice(0, LONG_TITLE - 2) + "…" : p.n.title
    const isHub = p.n.group === "hub"
    c.font = `400 13px ${FACE}`
    const half = c.measureText(title).width / 2 + 5
    const x = Math.max(half, Math.min(width - half, p.sx))
    const y = p.sy + p.sr + 19
    const box = { left: x - half, top: y - 14, right: x + half, bottom: y + 5 }
    if (taken.some((o) => box.left < o.right && box.right > o.left && box.top < o.bottom && box.bottom > o.top))
      continue
    taken.push(box)
    c.globalAlpha = 0.78
    c.fillStyle = ink.ground
    c.fillRect(box.left, box.top, half * 2, 19)
    c.globalAlpha = 1
    c.fillStyle = isHub ? ink.ink2 : ink.ink
    c.fillText(title, x, y)
  }
}
