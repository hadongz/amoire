<script>
  import Icon from "./Icon.svelte"
  import Stats from "./Stats.svelte"
  import Table from "./Table.svelte"
  import Trend from "./Trend.svelte"
  import { mark, marked, mean, newer, pieces, trend, when } from "./memory.js"
  let { scope, found, m, sel, onpick } = $props()
  const verdicts = $derived(trend(scope, 120))
  const work = $derived(pieces(found))
  const judged = $derived(scope.filter((n) => n.kind === "verdict"))
  const went = (how) => judged.filter((n) => n.went === how).length
  const last = $derived(verdicts.slice(-5).map((v) => v.mark))
  const before = $derived(verdicts.slice(-10, -5).map((v) => v.mark))
  const stats = $derived([
    ...(m.givenN ? [{ value: m.given.toFixed(1), label: `average of the ${m.givenN} scores you gave` }] : []),
    ...(m.readN ? [{ value: m.read.toFixed(1), label: `average of ${m.readN} read from your replies` }] : []),
    { value: went("wrong"), of: judged.length, label: "verdicts were on work that went wrong" },
    ...(before.length === 5
      ? [{ value: mean(last).toFixed(1), label: `last five marks, ${mean(before).toFixed(1)} for the five before` }]
      : []),
  ])
  const text = (f) => (a, b) => f(a).localeCompare(f(b))
  const COLS = [
    { id: "title", name: "Piece of work", sort: text((p) => p.title) },
    { id: "rounds", name: "Rounds, first to last", sort: (a, b) => a.rounds.length - b.rounds.length },
    {
      id: "last",
      name: "Last mark",
      number: true,
      sort: (a, b) => mark(a.last) - mark(b.last),
      none: (p) => mark(p.last) == null,
    },
    { id: "project", name: "Project", room: "wide", sort: text((p) => p.project) },
    { id: "date", name: "Judged", number: true, room: "middle", sort: (a, b) => newer(b.last, a.last) },
  ]
</script>

<div class="mt-5 grid grid-cols-[minmax(0,1fr)_minmax(0,1.6fr)] gap-x-12 gap-y-6 @max-md:grid-cols-1">
  <Stats items={stats} />
  <Trend {verdicts} {sel} {onpick} />
</div>
<h3 class="mt-7 mb-1 text-lg font-medium">By piece of work</h3>
<Table
  cols={COLS}
  rows={work.map((p) => ({ ...p, key: p.last.key, piece: p.key }))}
  first="date"
  {sel}
  {onpick}
  empty={judged.length ? "No verdict here fits the search." : "No verdict yet. One is saved when you judge some work."}
>
  {#snippet cell(p, id)}
    {#if id === "rounds"}<span class="-my-3 flex flex-wrap">
        {#each p.rounds as n (n.key)}<button
            aria-label="{n.title}: {marked(n)}"
            title={n.title}
            class={[
              "inline-flex h-11 min-w-11 items-center gap-1.25 px-1.5 text-ink tabular-nums hover:bg-line",
              n.key === sel && "bg-line",
            ]}
            onclick={(e) => {
              e.stopPropagation()
              onpick(n.key)
            }}
          >
            <Icon node={n} />{mark(n) ?? "–"}
          </button>{/each}
      </span>
    {:else if id === "last"}{#if mark(p.last) != null}<b class="font-normal text-ink">
          {p.last.score == null ? "~" : ""}{mark(p.last)}
        </b>{/if}
    {:else if id === "date"}{when(p.last)}
    {:else}<span>{p[id]}</span>{/if}
  {/snippet}
</Table>
<p class="mt-3.5 max-w-[80ch] text-xs text-ink2">
  Rounds belong together when agents gave them the same name, apart from a number such as v2. Your scores and the ones
  read from your replies (~) are never mixed into one average, except for the last five.
</p>
