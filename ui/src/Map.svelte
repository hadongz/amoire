<script>
  import { onMount, untrack } from "svelte"
  import { makeLayout } from "./layout.js"
  import { paint } from "./paint.js"

  let { nodes, links, near, project, hits, sel, fresh, onpick } = $props()
  let box
  let canvas
  let tip = $state(null)
  const lay = makeLayout()
  const still = matchMedia("(prefers-reduced-motion: reduce)")
  const dark = matchMedia("(prefers-color-scheme: dark)")
  let W = 0
  let H = 0
  let cam = { x: 0, y: 0, k: 1 }
  let fly = null // a move of the camera that is under way: { from, to, t0 }
  let moved = false // by the user, so it is not fitted again
  let settling = false
  let over = null // the key of the mark under the pointer
  let raf = 0
  let ink = {}

  const shown = (p) => (p.n.kind === "general" ? !project : !project || p.n.project === project)
  const wake = () => {
    raf ||= requestAnimationFrame(frame)
  }
  const colours = () => {
    const s = getComputedStyle(document.documentElement)
    ink = Object.fromEntries(
      ["ground", "region", "ink", "ink2", "link", "lesson", "verdict", "fact", "hub"].map((k) => [
        k,
        s.getPropertyValue("--" + k).trim(),
      ]),
    )
  }

  function go(to) {
    if (still.matches || !W) {
      cam = to
      fly = null
    } else fly = { from: { ...cam }, to, t0: performance.now() }
    wake()
  }
  export function fit(jump) {
    const ps = [...lay.at.values()].filter((p) => shown(p))
    if (!ps.length || !W) return
    const x0 = Math.min(...ps.map((p) => p.x)) - 55
    const x1 = Math.max(...ps.map((p) => p.x)) + 55
    const y0 = Math.min(...ps.map((p) => p.y)) - 85
    const y1 = Math.max(...ps.map((p) => p.y)) + 55
    const k = Math.min(2.2, W / (x1 - x0), H / (y1 - y0))
    const to = { k, x: W / 2 - ((x0 + x1) / 2) * k, y: H / 2 - ((y0 + y1) / 2) * k }
    moved = false
    if (jump) {
      cam = to
      fly = null
      wake()
    } else go(to)
  }
  export function show(key) {
    const p = lay.at.get(key)
    if (!p) return
    const k = Math.max(cam.k, 1.5)
    moved = true
    go({ k, x: W / 2 - p.x * k, y: H / 2 - p.y * k })
  }
  export function zoom(f, x = W / 2, y = H / 2) {
    const c = fly ? fly.to : cam
    const k = Math.min(6, Math.max(0.15, c.k * f))
    fly = null
    cam = { k, x: x - ((x - c.x) * k) / c.k, y: y - ((y - c.y) * k) / c.k }
    moved = true
    wake()
  }

  $effect(() => {
    const ns = nodes
    const ls = links
    const nr = near
    untrack(() => {
      const first = !lay.at.size
      settling = lay.update(ns, ls, nr)
      if (settling && still.matches) {
        while (lay.tick());
        settling = false
      }
      if (first) fit(true)
      else if (!moved) fit()
    })
    wake()
  })
  $effect(() => {
    project
    untrack(() => fit())
  })
  $effect(() => {
    hits
    sel
    fresh
    wake()
  })

  function frame(now) {
    raf = 0
    let again = false
    if (settling) {
      settling = lay.tick()
      if (!settling && !moved) fit()
      again = true
    }
    if (fly) {
      const t = Math.min(1, (now - fly.t0) / 550)
      const e = 1 - (1 - t) ** 3
      const m = (k) => fly.from[k] + (fly.to[k] - fly.from[k]) * e
      cam = { x: m("x"), y: m("y"), k: m("k") }
      if (t === 1) fly = null
      again = true
    }
    if (draw(now) || again) wake()
  }

  function draw(now) {
    const context = canvas?.getContext("2d")
    if (!context || !W) return false
    return paint(context, {
      width: W,
      height: H,
      ratio: devicePixelRatio || 1,
      camera: cam,
      ink,
      now,
      still: still.matches,
      marks: [...lay.at.values()].filter(shown),
      links,
      near,
      hits,
      selected: sel,
      hovered: over,
      fresh,
    })
  }

  const spot = (e) => {
    const r = canvas.getBoundingClientRect()
    return [e.clientX - r.left, e.clientY - r.top]
  }
  function find(x, y) {
    let best = null
    let d = 1e9
    for (const p of lay.at.values()) {
      if (!shown(p)) continue
      const q = Math.hypot(p.x * cam.k + cam.x - x, p.y * cam.k + cam.y - y) - p.r * cam.k
      if (q < d) {
        d = q
        best = p
      }
    }
    return d < 9 ? best : null
  }
  let held = null
  function down(e) {
    const [x, y] = spot(e)
    const p = find(x, y)
    fly = null
    held = { p, x, y, from: p ? { x: p.x, y: p.y } : { ...cam }, went: false }
    canvas.setPointerCapture(e.pointerId)
  }
  function move(e) {
    const [x, y] = spot(e)
    if (held) {
      const dx = x - held.x
      const dy = y - held.y
      if (!held.went && Math.hypot(dx, dy) < 4) return
      held.went = moved = true
      tip = null
      if (held.p) {
        held.p.x = held.from.x + dx / cam.k
        held.p.y = held.from.y + dy / cam.k
        if (settling) {
          held.p.fx = held.p.x
          held.p.fy = held.p.y
        }
      } else cam = { ...cam, x: held.from.x + dx, y: held.from.y + dy }
      return wake()
    }
    const p = find(x, y)
    if ((p?.key || null) !== over) {
      over = p?.key || null
      wake()
    }
    tip = p && p.n.group !== "hub" ? { x: Math.min(x + 14, W - 270), y: Math.min(y + 16, H - 90), n: p.n } : null
  }
  function up() {
    if (held && !held.went) onpick(held.p?.n.group === "hub" ? null : held.p?.key || null)
    held = null
  }
  function leave() {
    over = null
    tip = null
    wake()
  }

  onMount(() => {
    colours()
    const size = new ResizeObserver(() => {
      const r = box.getBoundingClientRect()
      const D = devicePixelRatio || 1
      const had = W
      W = r.width
      H = r.height
      canvas.width = W * D
      canvas.height = H * D
      if (!had || !moved) fit(true)
      wake()
    })
    size.observe(box)
    const theme = () => {
      colours()
      wake()
    }
    dark.addEventListener("change", theme)
    const wheel = (e) => {
      e.preventDefault()
      const [x, y] = spot(e)
      zoom(Math.exp(-e.deltaY * (e.ctrlKey ? 0.01 : 0.0016)), x, y)
    }
    canvas.addEventListener("wheel", wheel, { passive: false })
    return () => {
      size.disconnect()
      dark.removeEventListener("change", theme)
      cancelAnimationFrame(raf)
    }
  })
</script>

<div class="map" bind:this={box}>
  <canvas
    bind:this={canvas}
    class={{ hand: !!tip }}
    role="img"
    aria-label="Map of memories and how they connect. The list beside it holds the same memories."
    onpointerdown={down}
    onpointermove={move}
    onpointerup={up}
    onpointercancel={() => (held = null)}
    onpointerleave={leave}
  ></canvas>
  {#if tip}<div class="tip" style="left:{tip.x}px;top:{tip.y}px">
      <b>{tip.n.title}</b><span>{tip.n.kind}{tip.n.part ? `, ${tip.n.part}` : ""}</span>
    </div>{/if}
  <div class="tools">
    <button onclick={() => zoom(1.4)} aria-label="Zoom in">+</button><button
      onclick={() => zoom(1 / 1.4)}
      aria-label="Zoom out">−</button
    ><button onclick={() => fit()}>Fit</button>
  </div>
</div>

<style>
  .map {
    position: relative;
    overflow: hidden;
    height: 100%;
  }
  canvas {
    position: absolute;
    inset: 0;
    width: 100%;
    height: 100%;
    cursor: grab;
    touch-action: none;
  }
  canvas.hand {
    cursor: pointer;
  }
  canvas:active {
    cursor: grabbing;
  }
  .tip {
    position: absolute;
    pointer-events: none;
    max-width: 260px;
    padding: 9px 12px;
    border-radius: 10px;
    background: var(--ink);
    color: var(--ground);
    font-size: 13px;
    line-height: 1.35;
  }
  .tip b {
    display: block;
    font-weight: 600;
  }
  .tip span {
    opacity: 0.72;
  }
  .tools {
    position: absolute;
    left: 20px;
    bottom: 20px;
    display: flex;
    gap: 2px;
    padding: 3px;
    border-radius: 12px;
    background: var(--ground);
    box-shadow: 0 0 0 1px var(--line);
  }
  .tools button {
    min-width: 36px;
    height: 34px;
    padding: 0 11px;
    border-radius: 9px;
    text-align: center;
    font-weight: 550;
  }
  .tools button:hover {
    background: var(--raise);
  }
</style>
