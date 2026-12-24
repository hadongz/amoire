<script>
  import { onMount, untrack } from "svelte"
  import { makeLayout, hull } from "./layout.js"

  let { nodes, links, near, project, hits, sel, fresh, onpick } = $props()
  let box, canvas, tip = $state(null)
  const lay = makeLayout(), still = matchMedia("(prefers-reduced-motion: reduce)"), dark = matchMedia("(prefers-color-scheme: dark)")
  let W = 0, H = 0, cam = { x: 0, y: 0, k: 1 }, fly = null, moved = false, settling = false, over = null, raf = 0, ink = {}

  const shown = p => p.n.kind === "general" ? !project : !project || p.n.project === project
  const wake = () => { raf ||= requestAnimationFrame(frame) }
  const colours = () => { const s = getComputedStyle(document.documentElement); ink = Object.fromEntries(["ground", "region", "ink", "ink2", "link", "lesson", "verdict", "fact", "hub"].map(k => [k, s.getPropertyValue("--" + k).trim()])) }

  function go(to) { if (still.matches || !W) { cam = to; fly = null } else fly = { from: { ...cam }, to, t0: performance.now() }; wake() }
  export function fit(jump) {
    const ps = [...lay.at.values()].filter(p => shown(p)); if (!ps.length || !W) return
    const x0 = Math.min(...ps.map(p => p.x)) - 55, x1 = Math.max(...ps.map(p => p.x)) + 55, y0 = Math.min(...ps.map(p => p.y)) - 85, y1 = Math.max(...ps.map(p => p.y)) + 55
    const k = Math.min(2.2, W / (x1 - x0), H / (y1 - y0)), to = { k, x: W / 2 - (x0 + x1) / 2 * k, y: H / 2 - (y0 + y1) / 2 * k }
    moved = false; if (jump) { cam = to; fly = null; wake() } else go(to)
  }
  export function show(key) { const p = lay.at.get(key); if (!p) return; const k = Math.max(cam.k, 1.5); moved = true; go({ k, x: W / 2 - p.x * k, y: H / 2 - p.y * k }) }
  export function zoom(f, x = W / 2, y = H / 2) { const c = fly ? fly.to : cam, k = Math.min(6, Math.max(.15, c.k * f)); fly = null; cam = { k, x: x - (x - c.x) * k / c.k, y: y - (y - c.y) * k / c.k }; moved = true; wake() }

  $effect(() => { const ns = nodes, ls = links, nr = near; untrack(() => { const first = !lay.at.size; settling = lay.update(ns, ls, nr); if (settling && still.matches) { while (lay.tick()); settling = false } if (first) fit(true); else if (!moved) fit() }); wake() })
  $effect(() => { project; untrack(() => fit()) })
  $effect(() => { hits; sel; fresh; wake() })

  function frame(now) {
    raf = 0; let again = false
    if (settling) { settling = lay.tick(); if (!settling && !moved) fit(); again = true }
    if (fly) { const t = Math.min(1, (now - fly.t0) / 550), e = 1 - (1 - t) ** 3, m = k => fly.from[k] + (fly.to[k] - fly.from[k]) * e; cam = { x: m("x"), y: m("y"), k: m("k") }; if (t === 1) fly = null; again = true }
    if (draw(now) || again) wake()
  }

  function shape(c, p, r) {
    c.beginPath()
    if (p.n.group === "verdict") c.roundRect(p.x - r * .88, p.y - r * .88, r * 1.76, r * 1.76, r * .38)
    else if (p.n.group === "fact") { c.moveTo(p.x, p.y - r * 1.1); c.lineTo(p.x + r * 1.05, p.y + r * .8); c.lineTo(p.x - r * 1.05, p.y + r * .8); c.closePath() }
    else c.arc(p.x, p.y, r, 0, 7)
  }

  function draw(now) {
    const c = canvas?.getContext("2d"); if (!c || !W) return false
    const D = devicePixelRatio || 1, k = cam.k; let busy = false
    c.setTransform(D, 0, 0, D, 0, 0); c.clearRect(0, 0, W, H); c.setTransform(D * k, 0, 0, D * k, D * cam.x, D * cam.y); c.lineJoin = c.lineCap = "round"
    const ps = [...lay.at.values()].filter(shown), focus = over || sel, close = focus && new Set([focus, ...(near.get(focus) || []).map(x => x.node.key)])
    const lit = p => close ? close.has(p.key) : !hits || p.n.group === "hub" || hits.has(p.key)
    // the ground of each project
    const areas = Map.groupBy ? Map.groupBy(ps.filter(p => p.n.kind !== "general"), p => p.n.project) : ps.reduce((m, p) => p.n.kind === "general" ? m : m.set(p.n.project, [...(m.get(p.n.project) || []), p]), new Map())
    const names = []
    c.fillStyle = c.strokeStyle = ink.region; c.lineWidth = 64
    for (const [name, group] of areas) {
      const h = hull(group); c.beginPath(); const mid = i => { const a = h[i % h.length], b = h[(i + 1) % h.length]; return [(a.x + b.x) / 2, (a.y + b.y) / 2] }; c.moveTo(...mid(0)); for (let i = 1; i <= h.length; i++) c.quadraticCurveTo(h[i % h.length].x, h[i % h.length].y, ...mid(i)); if (h.length === 1) c.lineTo(h[0].x + .01, h[0].y); c.closePath(); c.fill(); c.stroke()
      const top = h.reduce((a, p) => p.y < a.y ? p : a); names.push([name, (Math.min(...h.map(p => p.x)) + Math.max(...h.map(p => p.x))) / 2, top.y - 30])
    }
    // links
    for (const [a, rel, b] of links) {
      const p = lay.at.get(a), q = lay.at.get(b); if (!p || !q || !shown(p) || !shown(q)) continue
      const on = focus && (a === focus || b === focus), part = rel === "PART_OF", far = p.h !== q.h
      const faded = focus || hits && !(lit(p) && lit(q))
      c.globalAlpha = on ? 1 : faded ? .1 : far ? .5 : part ? .45 : .9
      c.strokeStyle = on && !part ? ink.ink : far ? ink.lesson : ink.link; c.lineWidth = (on && !part ? 1.8 : 1) / k; c.setLineDash(rel === "GENERAL" ? [4 / k, 5 / k] : [])
      const bend = part ? 0 : .14; c.beginPath(); c.moveTo(p.x, p.y); c.quadraticCurveTo((p.x + q.x) / 2 + (q.y - p.y) * bend, (p.y + q.y) / 2 - (q.x - p.x) * bend, q.x, q.y); c.stroke()
    }
    c.setLineDash([])
    // marks, biggest first
    for (const p of [...ps].sort((a, b) => b.r - a.r)) {
      const age = p.born ? Math.max(0, now - p.born) : 1e9, grow = still.matches || age > 450 ? 1 : 1 - (1 - age / 450) ** 3, r = p.r * grow; if (grow < 1) busy = true
      c.globalAlpha = lit(p) ? 1 : .16
      shape(c, p, r + 2); c.fillStyle = ink.region; c.fill(); shape(c, p, r); c.fillStyle = ink[p.n.group]; c.fill()
      if (p.n.core) { c.strokeStyle = ink.ink; c.lineWidth = 1.5; c.beginPath(); c.arc(p.x, p.y, r + 4.5, 0, 7); c.stroke() }
      if (p.key === sel) { c.strokeStyle = ink.ink; c.lineWidth = 2.5 / Math.max(1, k * .7); shape(c, p, r + 1); c.stroke() }
      if (fresh.has(p.key)) {
        c.strokeStyle = ink[p.n.group]; c.lineWidth = 2; c.beginPath(); c.arc(p.x, p.y, r + 9, 0, 7); c.stroke()
        if (age < 5400 && !still.matches) { const t = age % 1800 / 1800; c.globalAlpha *= 1 - t; c.beginPath(); c.arc(p.x, p.y, r + 9 + t * 38, 0, 7); c.stroke(); busy = true }
      }
    }
    // names, in screen pixels, the most important first; one that would cover another stays away
    c.setTransform(D, 0, 0, D, 0, 0); c.textAlign = "center"; c.textBaseline = "alphabetic"
    const taken = [], X = x => x * k + cam.x, Y = y => y * k + cam.y
    const write = (text, x, y, font, colour, alpha, must) => {
      c.font = font; const w = c.measureText(text).width / 2 + 4, r = [x - w, y - 14, x + w, y + 5]
      if (!must && taken.some(o => r[0] < o[2] && r[2] > o[0] && r[1] < o[3] && r[3] > o[1])) return
      taken.push(r); c.globalAlpha = alpha; c.strokeStyle = ink.region; c.lineWidth = 3.5; if (!must) c.strokeText(text, x, y); c.fillStyle = colour; c.fillText(text, x, y)
    }
    const face = "system-ui, -apple-system, sans-serif"
    for (const [name, x, y] of names) write(name, X(x), Y(y) - 9, `650 16px ${face}`, ink.ink, 1, true)
    const rank = p => (p.key === focus ? 1e4 : 0) + (close?.has(p.key) && close.size < 16 ? 5e3 : 0) + (p.n.kind === "part" || p.n.kind === "general" ? 2e3 : 0) + (p.n.core ? 1e3 : 0) + (fresh.has(p.key) ? 3e3 : 0) + p.r
    for (const p of [...ps].sort((a, b) => rank(b) - rank(a))) {
      if (rank(p) < 2e3 && k < 1.7 || focus && !close.has(p.key) && p.n.kind !== "part") continue
      const t = p.n.title, hub = p.n.group === "hub"; write(t.length > 32 ? t.slice(0, 30) + "…" : t, X(p.x), Y(p.y + p.r) + (fresh.has(p.key) ? 10 * k : 0) + 15, `${hub ? 550 : 450} ${hub ? 13 : 12}px ${face}`, hub ? ink.ink2 : ink.ink, lit(p) ? 1 : .3)
    }
    c.globalAlpha = 1; return busy
  }

  const spot = e => { const r = canvas.getBoundingClientRect(); return [e.clientX - r.left, e.clientY - r.top] }
  function find(x, y) {
    let best = null, d = 1e9
    for (const p of lay.at.values()) { if (!shown(p)) continue; const q = Math.hypot(p.x * cam.k + cam.x - x, p.y * cam.k + cam.y - y) - p.r * cam.k; if (q < d) { d = q; best = p } }
    return d < 9 ? best : null
  }
  let held = null
  function down(e) { const [x, y] = spot(e), p = find(x, y); fly = null; held = { p, x, y, from: p ? { x: p.x, y: p.y } : { ...cam }, went: false }; canvas.setPointerCapture(e.pointerId) }
  function move(e) {
    const [x, y] = spot(e)
    if (held) {
      const dx = x - held.x, dy = y - held.y; if (!held.went && Math.hypot(dx, dy) < 4) return
      held.went = moved = true; tip = null
      if (held.p) { held.p.x = held.from.x + dx / cam.k; held.p.y = held.from.y + dy / cam.k; if (settling) { held.p.fx = held.p.x; held.p.fy = held.p.y } } else cam = { ...cam, x: held.from.x + dx, y: held.from.y + dy }
      return wake()
    }
    const p = find(x, y); if ((p?.key || null) !== over) { over = p?.key || null; wake() }
    tip = p && p.n.group !== "hub" ? { x: Math.min(x + 14, W - 270), y: Math.min(y + 16, H - 90), n: p.n } : null
  }
  function up() { if (held && !held.went) onpick(held.p?.n.group === "hub" ? null : held.p?.key || null); held = null }
  function leave() { over = null; tip = null; wake() }

  onMount(() => {
    colours()
    const size = new ResizeObserver(() => { const r = box.getBoundingClientRect(), D = devicePixelRatio || 1, had = W; W = r.width; H = r.height; canvas.width = W * D; canvas.height = H * D; if (!had || !moved) fit(true); wake() }); size.observe(box)
    const theme = () => { colours(); wake() }; dark.addEventListener("change", theme)
    const wheel = e => { e.preventDefault(); const [x, y] = spot(e); zoom(Math.exp(-e.deltaY * (e.ctrlKey ? .01 : .0016)), x, y) }; canvas.addEventListener("wheel", wheel, { passive: false })
    return () => { size.disconnect(); dark.removeEventListener("change", theme); cancelAnimationFrame(raf) }
  })
</script>

<div class="map" bind:this={box}>
  <canvas bind:this={canvas} class={{ hand: !!tip }} role="img" aria-label="Map of memories and how they connect. The list beside it holds the same memories." onpointerdown={down} onpointermove={move} onpointerup={up} onpointercancel={() => (held = null)} onpointerleave={leave}></canvas>
  {#if tip}<div class="tip" style="left:{tip.x}px;top:{tip.y}px"><b>{tip.n.title}</b><span>{tip.n.kind}{tip.n.part ? `, ${tip.n.part}` : ""}</span></div>{/if}
  <div class="tools"><button onclick={() => zoom(1.4)} aria-label="Zoom in">+</button><button onclick={() => zoom(1 / 1.4)} aria-label="Zoom out">−</button><button onclick={() => fit()}>Fit</button></div>
</div>

<style>
  .map{position:relative;overflow:hidden;height:100%}
  canvas{position:absolute;inset:0;width:100%;height:100%;cursor:grab;touch-action:none}canvas.hand{cursor:pointer}canvas:active{cursor:grabbing}
  .tip{position:absolute;pointer-events:none;max-width:260px;padding:9px 12px;border-radius:10px;background:var(--ink);color:var(--ground);font-size:13px;line-height:1.35}
  .tip b{display:block;font-weight:600}.tip span{opacity:.72}
  .tools{position:absolute;left:20px;bottom:20px;display:flex;gap:2px;padding:3px;border-radius:12px;background:var(--ground);box-shadow:0 0 0 1px var(--line)}
  .tools button{min-width:36px;height:34px;padding:0 11px;border-radius:9px;text-align:center;font-weight:550}.tools button:hover{background:var(--raise)}
</style>
