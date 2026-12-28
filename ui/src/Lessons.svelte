<script>
  import Icon from "./Icon.svelte"
  import Filters from "./Filters.svelte"
  import Item from "./Item.svelte"
  import Stats from "./Stats.svelte"
  import Table from "./Table.svelte"
  import { RESULTS, newer, results, when } from "./memory.js"
  let { scope, found, m, traits, near, sel, onpick } = $props()
  let only = $state("all")
  const isLesson = (n) => n.group === "lesson"
  const lessons = $derived(found.filter(isLesson))
  const list = $derived(only === "all" ? lessons : lessons.filter((n) => results(n).includes(only)))
  const uses = $derived(m.helped + m.misled)
  const ignored = $derived(scope.filter((n) => isLesson(n) && n.ignored?.length).length)
  const most = $derived(Math.max(1, ...lessons.map((n) => n.helped || 0)))
  const from = (n) => (near.get(n.key) || []).filter((x) => x.rel === "PROVEN_BY" && !x.back).length
  const number = (f) => (a, b) => (f(a) || 0) - (f(b) || 0)
  const text = (f) => (a, b) => f(a).localeCompare(f(b))
  const reach = (n) => (n.general ? "every project" : n.project)
  const COLS = [
    { id: "title", name: "Lesson", sort: text((n) => n.title) },
    { id: "helped", name: "Helped", number: true, sort: number((n) => n.helped) },
    { id: "ignored", name: "Not followed", number: true, sort: number((n) => n.ignored?.length) },
    { id: "misled", name: "Misled", number: true, room: "middle", sort: number((n) => n.misled) },
    { id: "from", name: "Learned from", number: true, room: "wide", sort: number(from) },
    { id: "reach", name: "Holds in", room: "wide", sort: text(reach) },
    { id: "date", name: "Saved", number: true, room: "middle", sort: (a, b) => newer(b, a) },
  ]
</script>

<div class="mt-5">
  <Stats
    items={[
      { value: m.lessons, label: "lessons" },
      ...(uses ? [{ value: m.helped, of: uses, label: "uses helped, as agents say" }] : []),
      { value: ignored, of: m.lessons, label: "fitted once, but were not followed and the work failed" },
      {
        value: scope.filter((n) => isLesson(n) && results(n)[0] === "none").length,
        of: m.lessons,
        label: "have no result yet",
      },
    ]}
  />
</div>
<Filters
  label="What became of them"
  bind:value={only}
  options={[
    ["all", "All", lessons.length],
    ...Object.entries(RESULTS).map(([k, name]) => [k, name, lessons.filter((n) => results(n).includes(k)).length]),
  ]}
/>
<Table
  cols={COLS}
  rows={list}
  first="helped"
  {sel}
  {onpick}
  empty={m.lessons
    ? "No lesson here fits the filter or the search."
    : "No lesson is saved yet. An agent saves one when your verdict teaches something."}
>
  {#snippet cell(n, id)}
    {#if id === "title"}<Icon node={n} /><span>
        {n.title}<small class="line-clamp-1 text-xs text-ink2">{n.what}</small>
      </span>
    {:else if id === "helped"}{#if n.helped}<span class="inline-flex items-center gap-2 text-ink">
          <i class="h-1.5 rounded-r-[3px] bg-lesson @max-sm:hidden" style="width:{(n.helped / most) * 72}px"
          ></i>{n.helped}
        </span>{/if}
    {:else if id === "ignored"}{#if n.ignored?.length}<b class="font-medium text-ink">{n.ignored.length}</b>{/if}
    {:else if id === "misled"}{#if n.misled}<b class="font-medium text-wrong">{n.misled}</b>{/if}
    {:else if id === "from"}{from(n) || ""}
    {:else if id === "reach"}{reach(n)}
    {:else}{when(n)}{/if}
  {/snippet}
</Table>
<p class="mt-3.5 max-w-[80ch] text-xs text-ink2">
  An empty cell means none. "Not followed" counts only work that then went wrong or missed that very point. The order
  here doesn't change what agents are shown.
</p>
{#if traits.length}<h3 class="mt-8 mb-2 text-lg font-medium">How you tend to react</h3>
  <ul>
    {#each traits as n (n.key)}<li><Item node={n} {onpick} more={n.what} /></li>{/each}
  </ul>{/if}
