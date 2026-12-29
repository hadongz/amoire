<script>
  import Filters from "./Filters.svelte"
  import Settle from "./Settle.svelte"
  import Table from "./Table.svelte"
  import { STANDS, ago, day } from "./memory.js"
  let { wanted, sel, now, onpick } = $props()
  let only = $state("left")
  const FILTERS = {
    left: ["Open", (c) => !c.closed],
    claimed: ["Claimed fixed", (c) => c.state === "claimed"],
    back: ["Came back", (c) => c.times > 1],
    closed: ["Closed", (c) => c.closed],
    all: ["All", () => true],
  }
  const list = $derived(wanted.list.filter(FILTERS[only][1]))
  const text = (f) => (a, b) => f(a).localeCompare(f(b))
  const ORDER = Object.keys(STANDS)
  const COLS = [
    { id: "words", name: "What you said", sort: text((c) => c.last.words) },
    { id: "times", name: "Times said", number: true, room: "middle", sort: (a, b) => a.times - b.times },
    {
      id: "state",
      name: "Now",
      room: "middle",
      sort: (a, b) => ORDER.indexOf(a.state) - ORDER.indexOf(b.state),
    },
    { id: "part", name: "About", room: "wide", sort: text((c) => c.last.part || "") },
    { id: "project", name: "Project", room: "wide", sort: text((c) => c.project) },
    { id: "at", name: "Last said", number: true, room: "middle", sort: text((c) => c.last.at || "") },
    { id: "settle", name: "Settle", number: true, sort: (a, b) => !!a.closed - !!b.closed },
  ]
</script>

<Filters
  label="Which complaints"
  bind:value={only}
  options={Object.entries(FILTERS).map(([k, [name, fits]]) => [k, name, wanted.list.filter(fits).length])}
/>
<Table
  cols={COLS}
  rows={list}
  first="times"
  {sel}
  {onpick}
  empty={wanted.all.length
    ? "No complaint here fits the filter or the search."
    : "No complaint yet. When you ask for changes, an agent saves each one here in your words."}
>
  {#snippet cell(c, id)}
    {#if id === "words"}<span>
        <span class="font-words text-md">{c.last.words}</span>
        <!-- where the columns for it have no room -->
        {#if c.times > 1 || c.state !== "open"}<small class="hidden text-xs text-ink2 @max-sm:block">
            {[c.times > 1 && `Said ${c.times} times`, c.state !== "open" && STANDS[c.state]].filter(Boolean).join(", ")}
          </small>{/if}
      </span>
    {:else if id === "times"}<span class={{ "text-ink": c.times > 1 }}>{c.times}</span>
    {:else if id === "state"}<span class="whitespace-nowrap">{STANDS[c.state]}</span>
    {:else if id === "part"}{c.last.part || ""}
    {:else if id === "at"}{ago({ at: c.last.at, date: day(new Date(c.last.at)) }, now)}
    {:else if id === "settle"}<Settle complaint={c} isPlain />
    {:else}{c[id] || ""}{/if}
  {/snippet}
</Table>
