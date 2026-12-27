// The dust of the galaxy: two faint spiral arms on a flat disc of radius 1. It only gives the place its shape, it holds no memory

export const FIELDS = 4 // x, y, z and how bright

const ARMS = 2
const CORE = 0.3 // this share of it is the bright middle, the rest the arms
const TURNS = 1.9 // how far an arm winds, in radians, for each time its distance from the middle grows by e
const START = 0.6

/** The same sequence every time, so that the galaxy looks the same on every visit */
function seeded(seed) {
  let state = seed
  return () => {
    state = (state * 1664525 + 1013904223) >>> 0
    return state / 2 ** 32
  }
}

export function dust(count) {
  const random = seeded(7)
  const spread = () => random() + random() + random() - 1.5 // most of it near 0
  const points = new Float32Array(count * FIELDS)
  for (let i = 0; i < count; i++) {
    if (i < count * CORE) {
      const distance = 0.17 * Math.abs(spread())
      const angle = random() * 2 * Math.PI
      const bright = 1 - 2.4 * distance
      points.set([Math.cos(angle) * distance, spread() * 0.05, Math.sin(angle) * distance, bright], i * FIELDS)
      continue
    }
    const distance = 0.12 + 1.05 * random() ** 0.8
    const arm = ((i % ARMS) / ARMS) * 2 * Math.PI
    const angle = START + arm + TURNS * Math.log(distance) + (spread() * 0.2) / (0.35 + distance)
    const bright = (0.3 + 0.7 * random()) * (1 - 0.6 * distance)
    points.set([Math.cos(angle) * distance, spread() * 0.035, Math.sin(angle) * distance, bright], i * FIELDS)
  }
  return points
}

export const STAR_FIELDS = 3 // x and y from 0 to 1, and how bright

/** Stars far behind everything: they stay where they are when the galaxy turns, and hold no memory either */
export function stars(count) {
  const random = seeded(11)
  const points = new Float32Array(count * STAR_FIELDS)
  for (let i = 0; i < count; i++) points.set([random(), random(), random() ** 2], i * STAR_FIELDS) // few are bright
  return points
}
