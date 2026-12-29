<script>
  import { onMount, tick } from "svelte"
  import { MediaQuery, SvelteSet } from "svelte/reactivity"
  import Icon from "./Icon.svelte"
  import Map_ from "./Map.svelte"
  import Side from "./Side.svelte"
  import Choice from "./Choice.svelte"
  import Choices from "./Choices.svelte"
  import Complaint from "./Complaint.svelte"
  import Complaints from "./Complaints.svelte"
  import Lessons from "./Lessons.svelte"
  import Memories from "./Memories.svelte"
  import Page from "./Page.svelte"
  import Record from "./Record.svelte"
  import Scan from "./Scan.svelte"
  import Scores from "./Scores.svelte"
  import { KINDS, choices, complaints, metrics, newer, perProject, watch } from "./memory.js"
  import { calm, change } from "./motion.js"

  let graph = $state.raw({ nodes: [], links: [] })
  let isLoaded = $state(false)
  let status = $state("wait")
  let trouble = $state("")
  let project = $state("")
  let query = $state("")
  let sel = $state(null)
  const PAGES = {
    map: "Map",
    memories: "Memories",
    choices: "Choices",
    complaints: "Complaints",
    lessons: "Lessons",
    scores: "Scores",
    scan: "Scan",
  }
  let page = $state("map")
  let trail = $state([]) // what was open before, when one record led to the next
  let scanned = $state.raw(null) // the last scan, kept while another page is open
  let now = $state(new Date())
  let map = $state()
  let panel = $state()
  const FOLDED = "amoire.side" // kept in this browser
  let isFolded = $state(readFolded())
  const isWide = new MediaQuery("min-width: 901px") // on a phone the side bar stands under the map and stays
  const isSideOpen = $derived(!isWide.current || !isFolded || !!sel) // what was picked on the map needs a place to be read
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
    const t = [n.id, n.title, n.what, n.short, n.lesson, n.ask, n.said, n.part, n.kind].join(" ").toLowerCase()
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
  const node = $derived((sel && by.get(sel)) || null)

  const asked = $derived(choices(graph, project, by, words))
  const choice = $derived((sel && asked.all.find((c) => c.key === sel)) || null)
  const toJudge = $derived(asked.all.filter((c) => c.state === "judge").length)
  const wanted = $derived(complaints(graph, project, words))
  const complaint = $derived((sel && wanted.all.find((c) => c.key === sel)) || null)
  const finding = $derived(
    {
      complaints:
        "What you wanted changed, in your words. An agent can only claim that it is fixed: it stays open until you close it.",
      choices: toJudge
        ? `${toJudge} ${toJudge === 1 ? "choice has" : "choices have"} judged work, but you haven't said whether the choice itself was good.`
        : "What agents asked before a costly step, what they did, and what you said of it.",
      lessons: "What your verdicts taught, and whether it helped when agents followed it.",
      scores: "How good you found the work, and whether later rounds got better.",
      memories: "Everything amoire remembers.",
      scan: "Choices no verdict judged, and records with something wrong.",
    }[page],
  )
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

  /** The page and what is open on it stand in the address, so a reload, the way back and a second window keep them */
  function read() {
    const [name, ...rest] = decodeURIComponent(location.hash.slice(1)).split("/")
    page = name in PAGES ? name : "map"
    sel = rest.join("/") || null
    trail = []
    if (page === "map" && sel) showOnMap(sel)
  }
  function follow() {
    const [name, key] = location.hash.slice(1).split("/")
    const order = Object.keys(PAGES)
    const by = order.indexOf(name in PAGES ? name : "map") - order.indexOf(page)
    change(by > 0 ? "next" : by < 0 ? "before" : beside(key), read)
  }
  const beside = (key) => (!key ? "close" : sel ? "swap" : "open")
  function readFolded() {
    try {
      return localStorage.getItem(FOLDED) === "yes"
    } catch {
      return false // storage is switched off in this browser
    }
  }
  function fold() {
    isFolded = isSideOpen
    if (isFolded && sel) open(null)
    try {
      localStorage.setItem(FOLDED, isFolded ? "yes" : "no")
    } catch {
      // switched off or full: the next visit starts with the side bar open
    }
  }
  async function showOnMap(key) {
    await tick() // the map is there again
    map?.show(key)
  }
  /** inside: from a record that is open, so there is a way back to it */
  function open(key, inside = false) {
    move(key, () => {
      trail = key && inside && sel ? [...trail, sel] : []
      pick(key)
    })
  }
  function back() {
    move(trail.at(-1), () => {
      const key = trail.at(-1)
      trail = trail.slice(0, -1)
      pick(key)
    })
  }
  /** The map moves by itself: its side bar slides, and it flies to what was picked */
  const move = (key, update) => (page === "map" || key === sel ? update() : change(beside(key), update))
  const nameOf = (key) => {
    const name =
      by.get(key)?.title ||
      asked.all.find((c) => c.key === key)?.choosing ||
      wanted.all.find((c) => c.key === key)?.last.words ||
      "Back"
    return name.length > 40 ? name.slice(0, 40).trimEnd() + " ..." : name
  }
  function pick(key, go) {
    sel = key
    history.replaceState(null, "", `#${page}${key ? `/${encodeURIComponent(key)}` : ""}`)
    if (!key) return
    fresh.delete(key)
    if (go) {
      if (project && by.get(key)?.project !== project) project = ""
      map?.show(key)
    } else if (page === "map") reveal()
  }
  /** Escape goes back one step: from the open memory, then from the chosen project */
  function release() {
    if (sel) open(null)
    else project = ""
    map?.release()
  }
  /** On a phone the side bar is under the galaxy: what was picked there must come into sight */
  function reveal() {
    if (panel.getBoundingClientRect().top < innerHeight * 0.4) return
    requestAnimationFrame(() => panel.scrollIntoView({ behavior: calm ? "auto" : "smooth" }))
  }
  onMount(() => {
    read()
    const stop = watch(
      (next, first) => {
        if (!first) for (const n of next.nodes) if (n.group !== "hub" && !by.has(n.key)) fresh.add(n.key)
        const keys = new Set([...next.nodes, ...(next.choices || []), ...(next.complaints || [])].map((x) => x.key))
        for (const k of fresh) if (!keys.has(k)) fresh.delete(k)
        graph = next
        isLoaded = true
        now = new Date()
        if (sel && !keys.has(sel)) open(null)
        else if (first && sel && page === "map") showOnMap(sel)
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
  onhashchange={follow}
  onkeydown={(e) => {
    if (e.key === "Escape") release()
    if (e.key === "/" && !/INPUT|SELECT/.test(e.target.tagName)) {
      e.preventDefault()
      document.getElementById("q").focus()
    }
  }}
/>

<div class="grid h-full grid-rows-[auto_minmax(0,1fr)] max-md:block max-md:h-auto">
  <header
    class="flex items-center gap-x-5 px-6 py-1.5 max-lg:flex-wrap max-lg:gap-x-3.5 max-md:gap-x-4 max-md:px-4 max-md:py-1"
  >
    <h1 class="text-2xl leading-tight font-medium max-md:-order-2 max-md:text-[21px]">amoire</h1>
    <!-- as wide as the name in it, so that the arrow stays beside it; older browsers keep the full width -->
    <select
      class="select-arrow field-sizing-content h-11 max-w-60 appearance-none pr-5 text-lg max-lg:max-w-40 max-lg:flex-none max-lg:text-ellipsis max-md:-order-2"
      bind:value={project}
      aria-label="Project"
    >
      <option class="bg-raise" value="">All projects</option>{#each projects as p}<option class="bg-raise">
          {p}
        </option>{/each}
    </select>
    <!-- seven names and their numbers need a line of their own in a narrower window -->
    <nav
      class="flex flex-wrap gap-x-5.5 max-lg:order-last max-lg:w-full max-md:order-none max-md:gap-x-4 max-md:text-sm"
      aria-label="Pages"
    >
      {#each Object.entries(PAGES) as [k, name]}<a
          class="relative flex h-11 items-center gap-1.5 whitespace-nowrap text-ink2 hover:text-ink aria-[current]:text-ink"
          href="#{k}"
          aria-current={page === k ? "page" : undefined}
        >
          {#if page === k}<i class="absolute inset-x-0 bottom-0 h-0.5 bg-lesson [view-transition-name:mark]"
            ></i>{/if}{name}{#if k === "choices" && toJudge}<b class="text-xs font-medium text-lesson">
              {toJudge}<i class="sr-only"> to judge</i>
            </b>{/if}{#if k === "complaints" && wanted.left}<b class="text-xs font-medium text-lesson">
              {wanted.left}<i class="sr-only"> open</i>
            </b>{/if}{#if k === "memories" && fresh.size}<b class="text-xs font-medium text-lesson">
              {fresh.size}<i class="sr-only"> new</i>
            </b>{/if}
        </a>{/each}
    </nav>
    <span
      class={status === "live" ? "sr-only" : "ml-auto text-sm whitespace-nowrap text-ink2 max-md:-order-1"}
      role="status"
    >
      {status === "live" ? "Up to date" : status === "off" ? "Not connected" : "Loading"}
    </span>
    <div
      class={[
        "flex shrink grow-0 basis-70 items-center gap-3 text-ink2 max-lg:basis-50 max-md:shrink-0 max-md:grow max-md:basis-full",
        status === "live" && "ml-auto",
      ]}
    >
      <label for="q">Search</label><input
        class="h-11 flex-1 rounded-none border-b border-field text-md text-ink focus:border-b-2 focus:border-lesson focus:outline-0"
        id="q"
        type="search"
        autocomplete="off"
        bind:value={query}
      />
    </div>
    <!-- only the map has a side bar; the place is kept, so nothing in the top bar shifts between pages -->
    <button
      class={[
        "-mr-3 grid size-11 flex-none place-items-center text-ink2 hover:text-ink max-md:hidden",
        page !== "map" && "invisible",
      ]}
      aria-expanded={isSideOpen}
      aria-controls={page === "map" ? "side" : undefined}
      aria-label="Side bar"
      title={isSideOpen ? "Hide the side bar" : "Show the side bar"}
      onclick={fold}
    >
      <svg class="w-5 fill-none stroke-current stroke-[1.5]" viewBox="0 0 20 20" aria-hidden="true">
        <rect x="2.5" y="3.5" width="15" height="13" rx="2" /><path
          class={["transition-transform", !isSideOpen && "translate-x-[3px]"]}
          d="M12.5 3.5v13"
        />
      </svg>
    </button>
  </header>
  {#if page === "map"}<main
      class={[
        "grid transition-[grid-template-columns] [--side:404px] [view-transition-name:content] max-lg:[--side:340px] max-md:block",
        isSideOpen ? "grid-cols-[minmax(0,1fr)_var(--side)]" : "grid-cols-[minmax(0,1fr)_0px]",
      ]}
      ontransitionend={(e) => e.target === e.currentTarget && sel && map?.show(sel)}
    >
      <!-- on a phone the galaxy comes first; what the marks mean stands under it -->
      <div class="grid min-h-0 grid-rows-[auto_minmax(0,1fr)_auto] max-md:block max-sm:flex max-sm:flex-col">
        <div class="flex flex-wrap gap-x-4.5 px-6 text-ink2 max-md:px-4">
          <div class="flex flex-wrap gap-x-4.5" role="group" aria-label="Kinds that are shown">
            {#each Object.entries(KINDS) as [k, name]}<button
                class="flex h-11 min-w-11 items-center gap-1.5 whitespace-nowrap hover:text-ink"
                aria-pressed={show[k]}
                onclick={() => (show[k] = !show[k])}
              >
                <Icon node={{ group: k, went: "right" }} />{#if show[k]}<b class="font-normal text-ink">{kinds[k]}</b>
                  {kinds[k] === 1 ? name.toLowerCase().slice(0, -1) : name.toLowerCase()}{:else}{name.toLowerCase()} hidden{/if}
              </button>{/each}
          </div>
          <p class="flex flex-wrap gap-x-4.5 text-sm">
            <span class="flex h-11 items-center gap-1.5 whitespace-nowrap">
              <Icon node={{ group: "verdict", went: "wrong" }} />went wrong
            </span>
            <span class="flex h-11 items-center gap-1.5 whitespace-nowrap">
              <Icon node={{ group: "verdict" }} />in between
            </span>
            <span class="flex h-11 items-center gap-1.5 whitespace-nowrap">
              <i
                class="size-4.5 bg-[radial-gradient(circle,var(--color-ink)_18%,color-mix(in_srgb,var(--color-ink)_35%,transparent)_30%,transparent_70%)]"
              ></i>saved today
            </span>
          </p>
        </div>
        <div class="relative max-md:h-[max(400px,58svh)] max-sm:-order-1">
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
          {#if message}<p
              class="absolute top-1/2 left-1/2 w-max max-w-[min(440px,90%)] -translate-1/2 bg-ground px-4 py-2.5 text-center text-lg"
              role="status"
            >
              {message}
            </p>{/if}
        </div>
        {#if all.length}<div
            class="flex flex-wrap gap-x-8 px-6 pt-1 pb-2.5 text-ink2 max-md:grid max-md:px-4 max-md:py-2"
          >
            <a class="leading-11 hover:text-ink" href="#memories">
              <b class="text-xl font-medium text-ink">{m.total.toLocaleString()}</b>
              {m.total === 1 ? "memory" : "memories"}
            </a>
            <a class="leading-11 hover:text-ink" href="#lessons">
              {#if uses}Lessons helped in <b class="text-xl font-medium text-ink">{m.helped} of {uses}</b> uses{:else}No
                lesson has a result yet{/if}
            </a>
            <a class="leading-11 hover:text-ink" href="#choices">
              {#if asked.sessions}<b class="text-xl font-medium text-ink">{asked.recalled} of {asked.sessions}</b> sessions
                called recall{:else}No session has called recall yet{/if}
            </a>
            <a class="leading-11 hover:text-ink" href="#scores">
              {#if m.givenN}<b class="text-xl font-medium text-ink">{m.given.toFixed(1)}</b> average score{:else}You
                gave no score yet{/if}
            </a>
          </div>{/if}
      </div>
      <!-- only the opening moves: what stands in it keeps its width, so no line breaks anew on the way -->
      <div
        class={[
          "min-h-0 overflow-hidden border-l border-line transition-[visibility] max-md:overflow-visible max-md:border-0",
          !isSideOpen && "invisible",
        ]}
        id="side"
        inert={!isSideOpen}
      >
        <Side
          bind:pane={panel}
          {list}
          {m}
          {node}
          {near}
          {fresh}
          {now}
          {message}
          {by}
          isLive={status === "live"}
          onpick={pick}
        />
      </div>
    </main>
  {:else if !isLoaded}<p class="p-6 text-ink2" role="status">{message}</p>
  {:else}{#key page}<Page
        title={PAGES[page]}
        {finding}
        sel={node || choice || complaint ? sel : null}
        onclose={() => open(null)}
        back={trail.length ? nameOf(trail.at(-1)) : ""}
        onback={back}
      >
        {#if page === "choices"}<Choices {asked} {sel} {now} onpick={open} />
        {:else if page === "complaints"}<Complaints {wanted} {sel} {now} onpick={open} />
        {:else if page === "lessons"}<Lessons {scope} {found} {m} {traits} {near} {sel} onpick={open} />
        {:else if page === "scores"}<Scores {scope} {found} {m} {sel} onpick={open} />
        {:else if page === "scan"}<Scan bind:found={scanned} {project} {by} onpick={open} />
        {:else}<Memories {scope} {found} {m} {near} {sel} {now} onpick={open} />{/if}
        {#snippet detail()}
          {#if choice}{#key sel}<Choice {choice} {now} onpick={(key) => open(key, true)} />{/key}
          {:else if complaint}{#key sel}<Complaint {complaint} {by} {now} onpick={(key) => open(key, true)} />{/key}
          {:else if node}<Record
              {node}
              {near}
              {by}
              onpick={(key) => open(key, true)}
              onmap={(key) => (location.hash = `map/${encodeURIComponent(key)}`)}
            />{/if}
        {/snippet}
      </Page>{/key}{/if}
</div>
