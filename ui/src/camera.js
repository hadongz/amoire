// How the galaxy is seen: turned, zoomed, and with some depth

const EYE = 5 // how far away the eye is; the galaxy is 2 wide

/** view: { yaw, pitch, zoom, x, y, z (the place in the middle of the picture) }, size: { width, height, scale }.
 * Returns a function that writes where a place is on the screen into out: x, y, depth (more is nearer), s (its scale) */
export function projector(view, { width, height, scale }) {
  const cy = Math.cos(view.yaw)
  const sy = Math.sin(view.yaw)
  const cp = Math.cos(view.pitch)
  const sp = Math.sin(view.pitch)
  const unit = scale * view.zoom
  return (x, y, z, out) => {
    const dx = x - view.x
    const dy = y - view.y
    const dz = z - view.z
    const near = dz * cy - dx * sy
    const depth = dy * sp + near * cp
    const s = EYE / (EYE - depth)
    out.x = width / 2 + (dx * cy + dz * sy) * unit * s
    out.y = height / 2 - (dy * cp - near * sp) * unit * s
    out.depth = depth
    out.s = s
    return out
  }
}
