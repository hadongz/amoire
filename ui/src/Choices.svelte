<script>
  import Filters from "./Filters.svelte"
  import Icon from "./Icon.svelte"
  import Stats from "./Stats.svelte"
  import Strip from "./Strip.svelte"
  import Table from "./Table.svelte"
  import { STATES, ago, day, mark } from "./memory.js"
  let { asked, sel, now, onpick } = $props()
  let only = $state("all")
  const list = $derived(only === "all" ? asked.list : asked.list.filter((c) => c.state === only))
  const count = (state) => asked.list.filter((c) => c.state === state).length
  const judged = $derived(asked.good + asked.bad)
  const stats = $derived([
    { value: asked.recalled, of: asked.sessions, label: "sessions called recall" },
    { value: asked.asked, of: asked.sessions, label: "sessions asked before a costly step" },
    { value: judged, of: asked.all.length, label: "choices you judged" },
    ...(asked.told
      ? [{ value: asked.planned, of: asked.told, label: "went as planned, where the agent said it" }]
      : []),
  ])
  const text = (f) => (a, b) => f(a).localeCompare(f(b))
  const ORDER = Object.keys(STATES)
  const COLS = [
    { id: "choosing", name: "Asked about", sort: text((c) => c.choosing || "") },
    { id: "state", name: "The choice", sort: (a, b) => ORDER.indexOf(a.state) - ORDER.indexOf(b.state) },
    {
      id: "work",
      name: "The work",
      number: true,
      sort: (a, b) => mark(a.end) - mark(b.end),
      none: (c) => mark(c.end) == null,
    },
    { id: "took", name: "It went", room: "wide", sort: text((c) => c.took || ""), none: (c) => !c.took },
    { id: "project", name: "Project", room: "wide", sort: text((c) => c.project) },
    { id: "at", name: "Asked", number: true, room: "middle", sort: text((c) => c.at || "") },
  ]
</script>

<div class="mt-5 grid grid-cols-[minmax(0,1fr)_minmax(0,1.2fr)] gap-x-12 gap-y-6 @max-md:grid-cols-1">
  <Stats items={stats} />
  {#if asked.all.some((c) => mark(c.end) != null)}<Strip choices={asked.list} {sel} {onpick} />{/if}
</div>
<Filters
  label="Which choices"
  bind:value={only}
  options={[["all", "All", asked.list.length], ...ORDER.map((k) => [k, STATES[k], count(k)])]}
/>
<Table
  cols={COLS}
  rows={list}
  first="at"
  {sel}
  {onpick}
  empty={asked.all.length
    ? "No choice here fits the filter or the search."
    : "No agent has asked yet. A choice appears here when an agent asks recall before a costly step."}
>
  {#snippet cell(c, id)}
    {#if id === "choosing"}<span>{c.choosing}</span>
    {:else if id === "state"}<span class={{ "text-ink": c.was }}>{STATES[c.state]}</span>
    {:else if id === "work"}{#if mark(c.end) != null}<span class="inline-flex items-center gap-1.5 text-ink">
          <Icon node={c.end} />{c.end.score == null ? "~" : ""}{mark(c.end)}
        </span>{/if}
    {:else if id === "at"}{ago({ at: c.at, date: day(new Date(c.at)) }, now)}
    {:else}{c[id] || ""}{/if}
  {/snippet}
</Table>
<p class="mt-3.5 text-xs text-ink2">
  The mark is for the work, with ~ if an agent read it from your reply. Only you say whether the choice was good.
</p>
