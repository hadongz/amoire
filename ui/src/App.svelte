<script>
  import { onMount } from "svelte"
  import { SvelteSet } from "svelte/reactivity"
  import Icon from "./Icon.svelte"
  import Map_ from "./Map.svelte"
  import Metrics from "./Metrics.svelte"
  import Side from "./Side.svelte"
  import Table from "./Table.svelte"
  import { KINDS, choices, metrics, newer, ranking, trend, watch } from "./memory.js"

  let graph = $state.raw({ nodes: [], links: [] })
  let status = $state("wait")
  let trouble = $state("")
  let project = $state("")
  let query = $state("")
  let sel = $state(null)
  let table = $state(false)
  let now = $state(new Date())
  let map = $state()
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
  const projects = $derived(graph.nodes.filter((n) => n.kind === "project").map((n) => n.project))
  const scope = $derived(graph.nodes.filter((n) => n.group !== "hub" && (!project || n.project === project)))
  const words = $derived(query.trim().toLowerCase().split(/\s+/).filter(Boolean))
  const found = $derived(
    scope.filter((n) => {
      const t = [n.id, n.title, n.what, n.lesson, n.ask, n.said, n.part, n.kind].join(" ").toLowerCase()
      return words.every((w) => t.includes(w))
    }),
  )
  const list = $derived(found.filter((n) => show[n.group]).sort(newer))
  const hits = $derived(list.length === scope.length ? null : new Set(list.map((n) => n.key)))
  const m = $derived(metrics(scope, now))
  const verdicts = $derived(trend(scope))
  const node = $derived((sel && by.get(sel)) || null)

  const asked = $derived(choices(graph, project, by, words))
  const ranks = $derived(ranking(found))
  const traits = $derived(graph.nodes.filter((n) => n.kind === "trait").sort(newer)) // a trait holds in every project

  function pick(key, go) {
    sel = key
    if (!key) return
    fresh.delete(key)
    if (!go) return
    if (project && by.get(key)?.project !== project) project = ""
    map?.show(key)
  }
  onMount(() => {
    const stop = watch(
      (next, first) => {
        if (!first) for (const n of next.nodes) if (n.group !== "hub" && !by.has(n.key)) fresh.add(n.key)
        const keys = new Set(next.nodes.map((n) => n.key))
        for (const k of fresh) if (!keys.has(k)) fresh.delete(k)
        graph = next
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
    if (e.key === "Escape") pick(null)
    if (e.key === "/" && !/INPUT|SELECT/.test(e.target.tagName)) {
      e.preventDefault()
      document.getElementById("q").focus()
    }
  }}
/>

<div class="page">
  <header>
    <h1>amoire</h1>
    <span class={["live", status === "off" && "off"]} role="status"
      ><i></i>{status === "live" ? "Live" : status === "off" ? "Not connected" : "Loading"}</span
    >
    <select id="project" bind:value={project} aria-label="Project"
      ><option value="">All projects</option>{#each projects as p}<option>{p}</option>{/each}</select
    >
    <div class="kinds" role="group" aria-label="Show">
      {#each Object.entries(KINDS) as [k, name]}<button aria-pressed={show[k]} onclick={() => (show[k] = !show[k])}
          ><Icon group={k} />{name}<span>{found.filter((n) => n.group === k).length}</span></button
        >{/each}
    </div>
    <input id="q" type="search" bind:value={query} placeholder="Search" aria-label="Search the memory" />
    <div class="kinds view" role="group" aria-label="View">
      <button aria-pressed={!table} onclick={() => (table = false)}>Map</button><button
        aria-pressed={table}
        onclick={() => (table = true)}>Table</button
      >
    </div>
  </header>
  <Metrics {m} {asked} {verdicts} {sel} onpick={(k) => pick(k, true)} />
  <main>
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
        onpick={(k) => pick(k)}
      />
      {#if table}<Table {list} {near} {sel} onpick={(k) => pick(k, true)} />{/if}
      {#if status === "off" && !graph.nodes.length}<div class="msg">
          The memory could not load. {trouble.includes("fetch")
            ? "Start it with: amoire map (from the source: python3 app.py)"
            : trouble}
        </div>{/if}
    </div>
    <Side {list} {asked} {ranks} {traits} {node} {near} {fresh} {now} many={scope.length} onpick={pick} />
  </main>
</div>

<style>
  .page {
    height: 100%;
    display: grid;
    grid-template-rows: auto auto minmax(0, 1fr);
  }
  header {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 10px 14px;
    padding: 12px 20px;
  }
  h1 {
    font-size: 21px;
    font-weight: 680;
    letter-spacing: -0.03em;
  }
  .live {
    display: flex;
    align-items: center;
    gap: 6px;
    font-size: 13px;
    color: var(--ink2);
    margin-right: auto;
  }
  .live i {
    width: 8px;
    height: 8px;
    border-radius: 50%;
    background: var(--fact);
  }
  .off i {
    background: none;
    box-shadow: inset 0 0 0 2px var(--verdict);
  }
  select,
  input {
    height: 36px;
    padding: 0 12px;
    border: 0;
    border-radius: 10px;
    background: var(--raise);
  }
  input {
    width: 200px;
  }
  .kinds {
    display: flex;
    gap: 2px;
    padding: 3px;
    border-radius: 12px;
    background: var(--raise);
  }
  .kinds button {
    display: flex;
    align-items: center;
    gap: 6px;
    height: 30px;
    padding: 0 10px;
    border-radius: 9px;
    color: var(--ink2);
  }
  .kinds button[aria-pressed="true"] {
    background: var(--ground);
    color: var(--ink);
  }
  .kinds button[aria-pressed="false"] {
    text-decoration: line-through;
  }
  .kinds span {
    color: var(--ink2);
    font-size: 13px;
  }
  .kinds.view button {
    text-decoration: none;
  }
  main {
    display: grid;
    grid-template-columns: minmax(0, 1fr) 350px;
  }
  main > :global(*) {
    min-height: 0;
  }
  .stage {
    position: relative;
  }
  .msg {
    position: absolute;
    inset: 0;
    display: grid;
    place-content: center;
    text-align: center;
    padding: 24px;
    color: var(--ink2);
  }
  @media (max-width: 900px) {
    .page {
      height: auto;
      display: block;
    }
    main {
      display: block;
    }
    .stage {
      height: 62vh;
    }
    header {
      padding-inline: 16px;
    }
    input {
      flex: 1;
      font-size: 16px;
    }
    .kinds {
      max-width: 100%;
      overflow-x: auto;
    }
  }
</style>
