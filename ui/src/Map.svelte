<script>
  import { onMount, untrack } from "svelte"
  import { projector } from "./camera.js"
  import { dust } from "./galaxy.js"
  import { makeLayout } from "./layout.js"
  import { day } from "./memory.js"
  import { makePainter } from "./paint.js"

  let { nodes, links, near, project, hits, sel, fresh, tally, onpick, onproject } = $props()

  const DUST = 2600
  const YAW = 0.42
  const SWAY = 0.3 // it turns this far to both sides,
  const SWAY_MS = 46000 // there and back in this time
  const SLOW_MS = 32 // while nothing but the galaxy moves, 30 pictures a second are enough
  const TOOLS = 44 // the buttons under it
  const NAMES = 58 // the room for names above and below it
  const EDGE = 24
  const COVERED = 1000 // the cost of a name over another name
  const TINY = 0.15 // a cluster of a few marks
  const TILTS = [0.5, 0.6, 0.7, 0.8, 0.9] // more would look flat

  const paint = makePainter(dust(DUST))
  const PLACES = "amoire.galaxy"
  const layout = makeLayout(readPlaces())
  const still = matchMedia("(prefers-reduced-motion: reduce)").matches
  let box
  let canvas
  let tip = $state(null)
  let isMoving = $state(false) // only when asked for
  let pointed = $state("") // the project whose name is under the pointer
  // from close by only its own name
  const named = $derived(
    [...tally].filter(([name]) => !project || name === project).map(([name, count]) => ({ name, count })),
  )
  const labels = $state({}) // project: its button
  let sides = {} // project: where its name stands: the side of the cluster, and shifted to the left or right
  let width = 0
  let height = 0
  let view = { yaw: YAW, pitch: 0.6, zoom: 1, x: 0, y: 0, z: 0 }
  let fly = null // a move of the camera that is under way: { from, to, start }
  let isMoved = false // by the user, so it is not fitted again
  let over = null // the key of the mark under the pointer
  let swayed = 0 // how long it has been swaying
  let last = 0
  let request = 0
  let ink = {}

  /** The regions stay where they were on the last visit, so that a place can be learned */
  function readPlaces() {
    try {
      return JSON.parse(localStorage.getItem(PLACES)) || {}
    } catch {
      return {} // storage is switched off in this browser: the regions are placed anew
    }
  }
  function savePlaces() {
    const places = Object.fromEntries([...layout.homes].map(([name, { x, y, z, R }]) => [name, { x, y, z, R }]))
    try {
      localStorage.setItem(PLACES, JSON.stringify({ ...readPlaces(), ...places }))
    } catch {
      // switched off or full: only the next visit places them anew
    }
  }

  const scale = () => Math.max(60, Math.min(width / 2.15, height / 1.2))
  const size = () => ({ width, height, scale: scale() })
  /** The whole galaxy, as big as it fits with the names, also when it has turned. Seen as far from above as the height
   * allows, because the marks then stand farthest apart */
  function whole() {
    const seen = TILTS.map((pitch) => fitted({ yaw: YAW, pitch, zoom: 1, x: 0, y: 0, z: 0 }))
    const most = Math.max(...seen.map((v) => v.zoom))
    return seen.findLast((v) => v.zoom > 0.97 * most)
  }
  function fitted(v) {
    for (let round = 0; round < 8; round++) {
      // moving it changes what is near and therefore bigger, so it is measured again
      const all = [-SWAY, 0, SWAY].flatMap((by) => [...edges({ ...v, yaw: YAW + by }).values()])
      if (!all.length) return v
      const [left, top] = [Math.min(...all.map((e) => e.left)), Math.min(...all.map((e) => e.top))]
      const [right, bottom] = [Math.max(...all.map((e) => e.right)), Math.max(...all.map((e) => e.bottom))]
      const more = Math.min(
        (width - 2 * EDGE) / (right - left),
        (height - TOOLS - 2 * NAMES) / (bottom - top),
        1.6 / v.zoom,
      )
      const middle = (top + bottom) / 2 + TOOLS / 2 / more
      v = slide({ ...v, zoom: v.zoom * more }, ((left + right) / 2 - width / 2) * more, (middle - height / 2) * more)
    }
    return v
  }
  const lit = (n) =>
    n.group === "hub" ? !project || n.project === project || n.kind === "general" : !hits || hits.has(n.key)
  const isSwaying = () => isMoving && !sel && !over && !held && !fly && !pointed && !project && !isMoved
  const wake = () => {
    request ||= requestAnimationFrame(frame)
  }
  const swaying = () => ({ ...view, yaw: view.yaw + SWAY * Math.sin((swayed / SWAY_MS) * 2 * Math.PI) })

  function go(to) {
    const from = swaying()
    swayed = 0
    view = from
    if (still || !width) view = to
    else fly = { from, to, start: performance.now() }
    chooseSides(to)
    wake()
  }
  /** Shows the whole galaxy, or the cluster of the chosen project */
  export function fit() {
    isMoved = false
    const home = layout.homes.get(project)
    if (!home) return go(whole())
    go({ ...whole(), zoom: Math.min(2.4, Math.max(1.25, 0.8 / home.R)), ...home.middle })
  }
  export function show(key) {
    const p = layout.at.get(key)
    if (!p) return
    const to = fly ? fly.to : swaying()
    const spot = projector(to, size())(p.x, p.y, p.z, {})
    if (spot.x > 60 && spot.x < width - 60 && spot.y > 40 && spot.y < height - 40) return wake() // in sight already
    isMoved = true
    go({ ...to, x: p.x, y: p.y, z: p.z })
  }
  /** Nothing is looked at any more, also if the pointer still rests on a mark or a name */
  export function release() {
    over = null
    tip = null
    pointed = ""
    wake()
  }
  /** (x, y) stays where it is on the screen */
  export function zoom(by, x = width / 2, y = height / 2) {
    const from = fly ? fly.to : swaying()
    const next = Math.min(6, Math.max(0.6, from.zoom * by))
    swayed = 0
    fly = null
    view = slide(
      { ...from, zoom: next },
      (x - width / 2) * (next / from.zoom - 1),
      (y - height / 2) * (next / from.zoom - 1),
    )
    isMoved = true
    chooseSides(view)
    wake()
  }
  /** Moves what is in the middle by so many pixels */
  function slide(v, dx, dy) {
    const unit = size().scale * v.zoom
    const right = dx / unit
    const up = -dy / unit
    return {
      ...v,
      x: v.x + right * Math.cos(v.yaw) + up * Math.sin(v.pitch) * Math.sin(v.yaw),
      y: v.y + up * Math.cos(v.pitch),
      z: v.z + right * Math.sin(v.yaw) - up * Math.sin(v.pitch) * Math.cos(v.yaw),
    }
  }

  /** The edges of every cluster on the screen */
  function edges(v) {
    const project = projector(v, size())
    const spot = {}
    const found = new Map()
    for (const p of layout.at.values()) {
      if (!p.h || p.n.group === "hub") continue
      project(p.x, p.y, p.z, spot)
      const e = found.get(p.h.name) || { left: Infinity, right: -Infinity, top: Infinity, bottom: -Infinity, spots: [] }
      e.left = Math.min(e.left, spot.x)
      e.right = Math.max(e.right, spot.x)
      e.top = Math.min(e.top, spot.y)
      e.bottom = Math.max(e.bottom, spot.y)
      e.spots.push([spot.x, spot.y])
      found.set(p.h.name, e)
    }
    return found
  }
  /** Where a name stands beside its cluster, always inside the picture */
  function beside({ left, right, top, bottom }, [side, shift, gap], label) {
    const [w, h] = [label.offsetWidth, label.offsetHeight]
    const x = side === "left" ? left - w - 10 : side === "right" ? right + 10 : (left + right - w) / 2 + (shift * w) / 2
    const y = side === "above" ? top - h - gap : side === "below" ? bottom + gap : (top + bottom - h) / 2
    const inX = Math.max(4, Math.min(width - w - 4, x))
    const inY = Math.max(4, Math.min(height - TOOLS - h, y))
    return { x: inX, y: inY, w, h, off: Math.hypot(inX - x, inY - y) }
  }
  /** For each name the side where it covers the fewest marks and no other name, in motion also when the galaxy has turned.
   * Chosen once and not while it turns, so that no name jumps */
  function chooseSides(v) {
    if (!width) return
    const turned = (isMoving ? [-SWAY, 0, SWAY] : [0]).map((by) => edges({ ...v, yaw: v.yaw + by }))
    // the name of the general lessons stands under the middle, see paint.js
    const core = projector(v, size())(0, 0, 0, {})
    const taken = turned.map(() => (layout.at.has("general") ? [{ x: core.x - 55, y: core.y - 6, w: 110, h: 36 }] : []))
    sides = {}
    const shown = [...layout.homes.values()].filter((h) => labels[h.name] && turned[0].has(h.name))
    for (const { name, R } of shown.sort((a, b) => a.R - b.R)) {
      const besideIt = R < TINY ? 10 : 60 // the name of a big one would be read as that of the next cluster
      let best = null
      const places = [
        ["above", 0, 8, 0],
        ["below", 0, 8, 1],
        ["above", -1, 8, 4],
        ["above", 1, 8, 4],
        ["below", -1, 8, 5],
        ["below", 1, 8, 5],
        ["right", 0, 8, besideIt],
        ["left", 0, 8, besideIt],
        ["below", 0, 44, 70], // under the name of another one
        ["below", 1, 44, 72],
        ["below", -1, 44, 72],
      ]
      for (const [side, shift, gap, dislike] of places) {
        const boxes = turned.map((all) => beside(all.get(name), [side, shift, gap], labels[name]))
        let cost = dislike
        boxes.forEach((o, k) => {
          const hits = (x, y, w = 0, h = 0) => x < o.x + o.w && x + w > o.x && y < o.y + o.h && y + h > o.y
          cost += o.off * 0.3
          for (const t of taken[k]) if (hits(t.x, t.y, t.w, t.h)) cost += COVERED
          for (const e of turned[k].values()) for (const [x, y] of e.spots) if (hits(x, y)) cost += 6
        })
        if (!best || cost < best.cost) best = { place: [side, shift, gap], cost, boxes }
      }
      const isFree = best.cost < COVERED // one name over another can't be read: then the smaller project keeps its name
      labels[name].style.visibility = isFree ? "" : "hidden"
      if (!isFree) continue
      sides[name] = best.place
      best.boxes.forEach((o, k) => taken[k].push(o))
    }
  }
  /** Names turn with their clusters */
  function moveNames(v) {
    const now = edges(v)
    for (const { name } of named) {
      const label = labels[name]
      if (!label || !now.has(name)) continue
      const { x, y } = beside(now.get(name), sides[name] || ["above", 0, 8], label)
      label.style.transform = `translate(${x.toFixed(1)}px,${y.toFixed(1)}px)`
    }
  }

  $effect(() => {
    nodes
    untrack(() => {
      const before = layout.homes.size
      layout.update(nodes, links, near)
      if (layout.homes.size !== before) {
        savePlaces()
        // at first the page has its size before it has memories
        if (width && !isMoved && !project) before ? fit() : (view = whole())
      }
    })
    wake()
  })
  $effect(() => {
    project
    untrack(() => fit())
  })
  $effect(() => {
    named // once their buttons are there, they can be measured
    isMoving
    untrack(() => chooseSides(fly ? fly.to : view))
    wake()
  })
  $effect(() => {
    hits
    sel
    fresh.size
    pointed
    isMoving
    wake()
  })

  function frame(now) {
    request = 0
    const context = canvas?.getContext("2d")
    if (!context || !width) return
    const sways = isSwaying()
    if (sways && now - last < SLOW_MS) return wake()
    if (sways) swayed += Math.min(100, now - last)
    last = now
    if (fly) {
      const t = Math.min(1, (now - fly.start) / 700)
      const ease = 1 - (1 - t) ** 3
      view = Object.fromEntries(Object.keys(fly.to).map((k) => [k, fly.from[k] + (fly.to[k] - fly.from[k]) * ease]))
      if (t === 1) fly = null
    }
    const seen = swaying()
    moveNames(seen)
    const goesOn = paint(context, {
      ...size(),
      ratio: devicePixelRatio || 1,
      view: seen,
      ink,
      now,
      today: day(new Date()),
      still,
      isMoving,
      marks: [...layout.at.values()],
      links,
      near,
      lit,
      selected: sel,
      hovered: over,
      fresh,
      region: pointed || project,
    })
    if (goesOn || fly || isSwaying()) wake()
  }

  const spot = (e) => {
    const r = canvas.getBoundingClientRect()
    return [e.clientX - r.left, e.clientY - r.top]
  }
  /** The mark at this place, the nearest to the eye if there are several */
  function find(x, y) {
    let best = null
    for (const p of layout.at.values()) {
      if (p.sx == null || (p.n.group === "hub" && p.n.kind !== "general") || !lit(p.n)) continue
      if (Math.hypot(p.sx - x, p.sy - y) > p.sr + 6) continue
      if (!best || p.depth > best.depth) best = p
    }
    return best
  }
  let held = null
  function down(e) {
    const [x, y] = spot(e)
    view = swaying()
    swayed = 0
    fly = null
    held = { x, y, from: view, isMove: e.shiftKey || e.button === 2, went: false }
    canvas.setPointerCapture(e.pointerId)
  }
  function move(e) {
    const [x, y] = spot(e)
    if (held) {
      const dx = x - held.x
      const dy = y - held.y
      if (!held.went && Math.hypot(dx, dy) < 4) return
      held.went = isMoved = true
      tip = null
      const pitch = Math.max(-1.3, Math.min(1.3, held.from.pitch + dy * 0.006))
      view = held.isMove ? slide(held.from, -dx, -dy) : { ...held.from, yaw: held.from.yaw + dx * 0.007, pitch }
      return wake()
    }
    if (e.pointerType === "touch") return
    const p = find(x, y)
    if ((p?.key || null) !== over) {
      over = p?.key || null
      wake()
    }
    tip = p ? { x: Math.min(x + 16, width - 270), y: Math.min(y + 18, height - 70), n: p.n } : null
  }
  function up() {
    const [was, p] = [held, held && find(held.x, held.y)]
    held = null
    if (was?.went) chooseSides(view)
    else if (was) onpick(p && p.n.group !== "hub" ? p.key : null)
    wake()
  }
  function leave() {
    over = null
    tip = null
    wake()
  }

  onMount(() => {
    const styles = getComputedStyle(document.documentElement)
    const names = ["ground", "ink", "ink2", "sky", "lesson", "verdict", "fact", "wrong", "quiet"]
    ink = Object.fromEntries(names.map((name) => [name, styles.getPropertyValue("--" + name).trim()]))
    const observer = new ResizeObserver(() => {
      const ratio = devicePixelRatio || 1
      width = box.clientWidth
      height = box.clientHeight
      canvas.width = width * ratio
      canvas.height = height * ratio
      if (!isMoved) view = fly ? fly.to : project ? view : whole()
      chooseSides(fly ? fly.to : view)
      wake()
    })
    observer.observe(box)
    document.fonts.ready.then(() => {
      chooseSides(fly ? fly.to : view) // the names are wider in their own font
      wake()
    })
    const wheel = (e) => {
      e.preventDefault()
      const lines = e.deltaMode === 1 ? 18 : 1 // some browsers count in lines
      zoom(Math.exp(-e.deltaY * lines * (e.ctrlKey ? 0.01 : 0.0016)), ...spot(e))
    }
    canvas.addEventListener("wheel", wheel, { passive: false })
    return () => {
      observer.disconnect()
      cancelAnimationFrame(request)
    }
  })
</script>

<div class="map" bind:this={box}>
  <!-- svelte-ignore a11y_no_interactive_element_to_noninteractive_role -->
  <canvas
    bind:this={canvas}
    class={{ hand: !!tip }}
    role="img"
    aria-label="A map with a mark for every memory, one cluster for each project. The list beside it holds the same memories."
    onpointerdown={down}
    onpointermove={move}
    onpointerup={up}
    onpointercancel={() => (held = null)}
    onpointerleave={leave}
    oncontextmenu={(e) => e.preventDefault()}
  ></canvas>
  {#each named as { name, count } (name)}
    <button
      bind:this={labels[name]}
      class={["callout", { quiet: sel }]}
      aria-pressed={project === name}
      onclick={() => onproject(project === name ? "" : name)}
      onpointerenter={() => (pointed = name)}
      onpointerleave={() => (pointed = "")}
      onfocus={() => (pointed = name)}
      onblur={() => (pointed = "")}
      ><b>{name}</b><small
        >{count.found < count.all ? `${count.found} of ${count.all}` : count.all}
        {count.all === 1 ? "memory" : "memories"}{#if count.wrong}<span>, <i>{count.wrong} went wrong</i></span
          >{/if}</small
      ></button
    >{/each}
  {#if tip && tip.n.key !== sel}<div class="tip" style="left:{tip.x}px;top:{tip.y}px">
      <b>{tip.n.title}</b><span
        >{tip.n.kind === "general"
          ? `${near.get("general").length} that other projects can recall when the job fits`
          : tip.n.kind + (tip.n.part ? `, ${tip.n.part}` : "")}</span
      >
    </div>{/if}
</div>
<div class="tools">
  <button onclick={() => zoom(1.4)} aria-label="Zoom in">+</button>
  <button onclick={() => zoom(1 / 1.4)} aria-label="Zoom out">−</button>
  <button onclick={() => (project ? onproject("") : fit())}>Whole map</button>
  {#if !still}<button onclick={() => (isMoving = !isMoving)}>{isMoving ? "Stop motion" : "Start motion"}</button>{/if}
</div>

<style>
  .map {
    position: absolute;
    inset: 0;
    overflow: hidden;
  }
  canvas {
    position: absolute;
    inset: 0;
    width: 100%;
    height: 100%;
    cursor: grab;
    touch-action: pan-y; /* a swipe up or down moves the page, one to the side turns the galaxy */
  }
  canvas.hand {
    cursor: pointer;
  }
  canvas:active {
    cursor: grabbing;
  }
  .callout {
    position: absolute;
    top: 0;
    left: 0;
    max-width: 240px;
    min-height: 44px;
    padding: 2px 6px;
    line-height: 1.3;
    text-align: center;
    text-shadow:
      0 0 4px var(--ground),
      0 0 4px var(--ground);
  }
  .callout b {
    display: block;
    font-size: 17px;
    font-weight: 500;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }
  .callout small {
    font-size: 13px;
    color: var(--ink2);
    white-space: nowrap;
  }
  .callout i {
    font-style: normal;
    color: var(--wrong);
  }
  .quiet small {
    visibility: hidden; /* while a memory is open, only the names stay */
  }
  @media (max-width: 720px) {
    .callout b {
      font-size: 14px;
    }
    .callout span {
      display: none;
    }
  }
  .callout:hover b,
  .callout[aria-pressed="true"] b {
    text-decoration: underline;
    text-decoration-thickness: 2px;
    text-underline-offset: 4px;
  }
  .tip {
    position: absolute;
    pointer-events: none;
    max-width: 260px;
    padding: 8px 12px;
    background: var(--ink);
    color: var(--ground);
    font-size: 14px;
    line-height: 1.35;
  }
  .tip b {
    display: block;
    font-weight: 400;
  }
  .tools {
    position: absolute;
    right: 12px;
    bottom: 0;
    display: flex;
    color: var(--ink2);
  }
  .tools button {
    min-width: 44px;
    height: 44px;
    padding: 0 10px;
    text-align: center;
  }
  .tools button:hover {
    color: var(--ink);
  }
</style>
