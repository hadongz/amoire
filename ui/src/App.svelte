<script>
  import { onMount } from "svelte"
  import { SvelteSet } from "svelte/reactivity"
  import Icon from "./Icon.svelte"
  import Map_ from "./Map.svelte"
  import Side from "./Side.svelte"
  import Table from "./Table.svelte"
  import { KINDS, choices, metrics, newer, perProject, ranking, trend, watch } from "./memory.js"

  let graph = $state.raw({ nodes: [], links: [] })
  let isLoaded = $state(false)
  let status = $state("wait")
  let trouble = $state("")
  let project = $state("")
  let query = $state("")
  let sel = $state(null)
  let table = $state(false)
  let tab = $state("Latest")
  let now = $state(new Date())
  let map = $state()
  let panel = $state()
  let show = $state({ lesson: true, verdict: true, fact: true })
  const fresh = new SvelteSet()

  const by = $derived(new Map(graph.nodes.map((n) => [n.key, n])))
  const near = $derived.by(() => {
    const m = new Map(graph.nodes.map((n) => [n.key, []]))
    for (const [a, rel, b] of graph.links) {
      const x = by.get(a)
      const y = by.get(b)
      if (!x || !y) continue
      const real = rel !== "PART_OF" && rel !== "GENERAL"
      m.get(a).push({ node: y, rel, back: 0, real })
      m.get(b).push({ node: x, rel, back: 1, real })
    }
    return m
  })
  const all = $derived(graph.nodes.filter((n) => n.group !== "hub"))
  const projects = $derived(graph.nodes.filter((n) => n.kind === "project").map((n) => n.project))
  const scope = $derived(project ? all.filter((n) => n.project === project) : all)
  const words = $derived(query.trim().toLowerCase().split(/\s+/).filter(Boolean))
  const matches = (n) => {
    const t = [n.id, n.title, n.what, n.lesson, n.ask, n.said, n.part, n.kind].join(" ").toLowerCase()
    return words.every((w) => t.includes(w))
  }
  const found = $derived(scope.filter(matches))
  const kinds = $derived(
    Object.fromEntries(Object.keys(KINDS).map((k) => [k, found.filter((n) => n.group === k).length])),
  )
  const list = $derived(found.filter((n) => show[n.group]).sort(newer))
  const isNarrowed = $derived(list.length < scope.length)
  const hits = $derived(project || isNarrowed ? new Set(list.map((n) => n.key)) : null)
  const tally = $derived(perProject(graph.nodes, isNarrowed ? hits : null))
  const m = $derived(metrics(scope, now))
  const uses = $derived(m.helped + m.misled)
  const verdicts = $derived(trend(scope))
  const node = $derived((sel && by.get(sel)) || null)

  const asked = $derived(choices(graph, project, by, words))
  const ranks = $derived(ranking(found))
  const traits = $derived(graph.nodes.filter((n) => n.kind === "trait").sort(newer)) // a trait holds in every project

  const message = $derived.by(() => {
    if (!isLoaded && status === "off") {
      const isGone = trouble.includes("etch") // "Failed to fetch" in Chrome, "NetworkError when attempting to fetch" in Firefox
      return `The memory could not load. ${isGone ? "Start it with: amoire map (from the source: python3 src/amoire/app.py)" : trouble}`
    }
    if (!isLoaded) return "Reading the memory"
    if (!all.length) return "Nothing is saved yet. Memories appear here once a session saves one."
    if (!list.length) return words.length ? `No memory matches “${query.trim()}”` : "All kinds are hidden"
    return ""
  })

  function pick(key, go) {
    sel = key
    if (!key) return
    fresh.delete(key)
    if (go) {
      if (project && by.get(key)?.project !== project) project = ""
      map?.show(key)
    } else reveal()
  }
  /** Escape goes back one step: from the open memory, then from the chosen project */
  function release() {
    if (sel) pick(null)
    else project = ""
    map?.release()
  }
  /** On a phone the side bar is under the galaxy: what was picked there must come into sight */
  function reveal() {
    if (panel.getBoundingClientRect().top < innerHeight * 0.4) return
    const calm = matchMedia("(prefers-reduced-motion: reduce)").matches
    requestAnimationFrame(() => panel.scrollIntoView({ behavior: calm ? "auto" : "smooth" }))
  }
  function open(name) {
    sel = null
    tab = name
    reveal()
  }
  onMount(() => {
    const stop = watch(
      (next, first) => {
        if (!first) for (const n of next.nodes) if (n.group !== "hub" && !by.has(n.key)) fresh.add(n.key)
        const keys = new Set(next.nodes.map((n) => n.key))
        for (const k of fresh) if (!keys.has(k)) fresh.delete(k)
        graph = next
        isLoaded = true
        now = new Date()
        if (sel && !keys.has(sel)) sel = null
        if (project && !keys.has("project:" + project)) project = ""
      },
      (s, why) => {
        status = s
        trouble = why || ""
      },
    )
    const clock = setInterval(() => (now = new Date()), 30000)
    return () => {
      stop()
      clearInterval(clock)
    }
  })
</script>

<svelte:window
  onkeydown={(e) => {
    if (e.key === "Escape") release()
    if (e.key === "/" && !/INPUT|SELECT/.test(e.target.tagName)) {
      e.preventDefault()
      document.getElementById("q").focus()
    }
  }}
/>

<div class="page">
  <header>
    <h1>amoire</h1>
    <select bind:value={project} aria-label="Project"
      ><option value="">All projects</option>{#each projects as p}<option>{p}</option>{/each}</select
    >
    <span class="state" role="status"
      >{status === "live" ? "Up to date" : status === "off" ? "Not connected" : "Loading"}</span
    >
    <div class="search">
      <label for="q">Search</label><input id="q" type="search" autocomplete="off" bind:value={query} />
    </div>
  </header>
  <main>
    <div class="left">
      <div class="bar">
        <div role="group" aria-label="Kinds that are shown">
          {#each Object.entries(KINDS) as [k, name]}<button aria-pressed={show[k]} onclick={() => (show[k] = !show[k])}
              ><Icon node={{ group: k, went: "right" }} />{#if show[k]}<b>{kinds[k]}</b>
                {kinds[k] === 1 ? name.toLowerCase().slice(0, -1) : name.toLowerCase()}{:else}{name.toLowerCase()} hidden{/if}</button
            >{/each}
        </div>
        <p class="key">
          <span><Icon node={{ group: "verdict", went: "wrong" }} />went wrong</span>
          <span><Icon node={{ group: "verdict" }} />in between</span>
          <span><i></i>saved today</span>
        </p>
        <div class="view" role="group" aria-label="View">
          <button aria-pressed={!table} onclick={() => (table = false)}>Map</button><button
            aria-pressed={table}
            onclick={() => (table = true)}>Table</button
          >
        </div>
      </div>
      <div class="stage">
        <Map_
          bind:this={map}
          nodes={graph.nodes}
          links={graph.links}
          {near}
          {project}
          {hits}
          {sel}
          {fresh}
          {tally}
          onpick={(k) => pick(k)}
          onproject={(name) => (project = name)}
        />
        {#if table && list.length}<Table {list} {near} {sel} onpick={(k) => pick(k)} />{/if}
        {#if message}<p class="message" role="status">{message}</p>{/if}
      </div>
      {#if all.length}<div class="facts">
          <button onclick={() => open("Latest")}
            ><b>{m.total.toLocaleString()}</b> {m.total === 1 ? "memory" : "memories"}</button
          >
          <button onclick={() => open("Lessons")}
            >{#if uses}Lessons helped in <b>{m.helped} of {uses}</b> uses{:else}No lesson has a result yet{/if}</button
          >
          <button onclick={() => open("Choices")}
            >{#if asked.sessions}<b>{asked.recalled} of {asked.sessions}</b> sessions called recall{:else}No session has
              called recall yet{/if}</button
          >
          <button onclick={() => open("Scores")}
            >{#if m.givenN}<b>{m.given.toFixed(1)}</b> average score{:else}You gave no score yet{/if}</button
          >
        </div>{/if}
    </div>
    <Side
      bind:tab
      bind:pane={panel}
      {list}
      {m}
      {asked}
      {ranks}
      {traits}
      {verdicts}
      {node}
      {near}
      {fresh}
      {now}
      {message}
      {project}
      {by}
      onpick={pick}
    />
  </main>
</div>

<style>
  .page {
    height: 100%;
    display: grid;
    grid-template-rows: auto minmax(0, 1fr);
  }
  header {
    display: flex;
    align-items: center;
    gap: 0 20px;
    padding: 6px 24px;
  }
  h1 {
    font-size: 24px;
    line-height: 1.2;
    font-weight: 500;
  }
  select {
    appearance: none;
    border: 0;
    height: 44px;
    padding: 0 20px 0 0;
    max-width: 240px;
    field-sizing: content; /* the arrow stays beside the name; older browsers keep the full width */
    font-size: 17px;
    background:
      linear-gradient(45deg, transparent 50%, var(--ink2) 50%) right 5px top 55% / 5px 5px no-repeat,
      linear-gradient(-45deg, transparent 50%, var(--ink2) 50%) right 0 top 55% / 5px 5px no-repeat;
  }
  option {
    background: var(--raise);
  }
  .state {
    font-size: 14px;
    color: var(--ink2);
  }
  .search {
    margin-left: auto;
    display: flex;
    align-items: center;
    gap: 12px;
    width: 356px;
    color: var(--ink2);
  }
  input {
    flex: 1;
    height: 44px;
    padding: 0;
    font-size: 16px;
    color: var(--ink);
    border: 0;
    border-bottom: 1px solid var(--field);
    border-radius: 0;
    background: none;
  }
  input:focus {
    outline: 0;
    border-bottom: 2px solid var(--lesson);
  }
  main {
    display: grid;
    grid-template-columns: minmax(0, 1fr) minmax(min-content, 404px);
  }
  main > :global(*) {
    min-height: 0;
  }
  .left {
    display: grid;
    grid-template-rows: auto minmax(0, 1fr) auto;
  }
  .stage {
    position: relative;
  }
  .bar,
  .bar div,
  .key {
    display: flex;
    flex-wrap: wrap;
    gap: 0 18px;
  }
  .bar {
    padding: 0 24px;
    color: var(--ink2);
  }
  .bar button,
  .key span {
    display: flex;
    align-items: center;
    gap: 6px;
    height: 44px;
    white-space: nowrap;
  }
  .bar button {
    min-width: 44px;
  }
  .bar b {
    font-weight: 400;
    color: var(--ink);
  }
  .bar button:hover {
    color: var(--ink);
  }
  .key {
    font-size: 14px;
  }
  .key i {
    width: 18px;
    height: 18px;
    background: radial-gradient(
      circle,
      var(--ink) 18%,
      color-mix(in srgb, var(--ink) 35%, transparent) 30%,
      transparent 70%
    );
  }
  .view {
    margin-left: auto;
  }
  .view button {
    justify-content: center;
  }
  .view button[aria-pressed="true"] {
    color: var(--ink);
    box-shadow: inset 0 -2px var(--lesson);
  }
  .facts {
    display: flex;
    flex-wrap: wrap;
    gap: 0 32px;
    padding: 4px 24px 10px;
    color: var(--ink2);
  }
  .facts button {
    min-height: 44px;
  }
  .facts button:hover {
    color: var(--ink);
  }
  .facts b {
    font-size: 20px;
    font-weight: 500;
    color: var(--ink);
  }
  .message {
    position: absolute;
    left: 50%;
    top: 50%;
    width: max-content;
    max-width: min(440px, 90%);
    padding: 10px 16px;
    transform: translate(-50%, -50%);
    text-align: center;
    font-size: 17px;
    background: var(--ground);
  }
  @media (max-width: 1180px) {
    main {
      grid-template-columns: minmax(0, 1fr) minmax(min-content, 340px);
    }
  }
  @media (max-width: 900px) {
    .page,
    main,
    .left {
      height: auto;
      display: block;
    }
    header {
      flex-wrap: wrap;
      gap: 0 16px;
      padding: 4px 16px;
    }
    h1 {
      font-size: 21px;
    }
    .state {
      margin-left: auto;
    }
    .search {
      width: 100%;
    }
    .stage {
      height: max(400px, 58svh);
    }
    .bar,
    .facts {
      padding-inline: 16px;
    }
    .facts {
      display: grid;
      padding-block: 8px;
    }
  }
  @media (max-width: 600px) {
    /* the galaxy comes first; what the marks mean stands under it */
    .left {
      display: flex;
      flex-direction: column;
    }
    .stage {
      order: -1;
    }
  }
</style>
