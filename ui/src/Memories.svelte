<script>
  import Icon from "./Icon.svelte"
  import Filters from "./Filters.svelte"
  import PerDay from "./PerDay.svelte"
  import Stats from "./Stats.svelte"
  import Table from "./Table.svelte"
  import { KINDS, mark, newer, perDay, when } from "./memory.js"
  let { scope, found, m, near, sel, now, onpick } = $props()
  let only = $state("all")
  const list = $derived(only === "all" ? found : found.filter((n) => n.group === only))
  const ties = (n) => (near.get(n.key) || []).filter((x) => x.real).length
  const text = (k) => (a, b) => (a[k] || "").localeCompare(b[k] || "")
  const COLS = [
    { id: "title", name: "Memory", sort: text("title") },
    { id: "kind", name: "Kind", room: "middle", sort: text("kind") },
    { id: "project", name: "Project", room: "wide", sort: text("project") },
    { id: "part", name: "Part", room: "wide", sort: text("part"), none: (n) => !n.part },
    { id: "mark", name: "Score", number: true, sort: (a, b) => mark(a) - mark(b), none: (n) => mark(n) == null },
    { id: "ties", name: "Links", number: true, room: "middle", sort: (a, b) => ties(a) - ties(b) },
    { id: "date", name: "Saved", number: true, sort: (a, b) => newer(b, a) },
  ]
</script>

<div class="mt-5 grid grid-cols-[minmax(0,1fr)_minmax(0,1.2fr)] gap-x-12 gap-y-6 @max-md:grid-cols-1">
  <Stats
    items={[
      { value: m.total.toLocaleString(), label: "memories" },
      { value: m.week, label: "new in 7 days" },
      { value: scope.filter((n) => ties(n)).length, of: m.total, label: "are linked to another one" },
    ]}
  />
  <PerDay days={perDay(scope, now)} />
</div>
<Filters
  label="Kinds"
  bind:value={only}
  options={[
    ["all", "All", found.length],
    ...Object.entries(KINDS).map(([k, name]) => [k, name, found.filter((n) => n.group === k).length]),
  ]}
/>
<Table
  cols={COLS}
  rows={list}
  first="date"
  {sel}
  {onpick}
  empty={scope.length
    ? "No memory here fits the filter or the search."
    : "Nothing is saved yet. Memories appear here once a session saves one."}
>
  {#snippet cell(n, id)}
    {#if id === "title"}<Icon node={n} /><span>{n.title}</span>
    {:else if id === "mark"}{#if n.score != null}<b class="font-normal text-ink">
          {n.score}
        </b>{:else if n.felt != null}~{n.felt}{/if}
    {:else if id === "ties"}{ties(n) || ""}
    {:else if id === "date"}{when(n)}
    {:else}{n[id] || ""}{/if}
  {/snippet}
</Table>
<p class="mt-3.5 text-xs text-ink2">A score with ~ was read by the agent from your reply.</p>
