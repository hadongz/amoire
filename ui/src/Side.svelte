<script>
  import { flip } from "svelte/animate"
  import { slide } from "svelte/transition"
  import { tick } from "svelte"
  import Item from "./Item.svelte"
  import Record from "./Record.svelte"
  import { ago } from "./memory.js"
  let { pane = $bindable(), list, m, node, near, by, fresh, message, now, isLive, onpick } = $props()
  const MOST = 60
  const ms = matchMedia("(prefers-reduced-motion: reduce)").matches ? 0 : 350
  const days = $derived.by(() => {
    const out = []
    for (const n of list.slice(0, MOST)) {
      if (out.at(-1)?.date !== n.date) out.push({ date: n.date, items: [] })
      out.at(-1).items.push(n)
    }
    return out
  })
  const dayName = (date) => ago({ date }, now).replace(/^./, (letter) => letter.toUpperCase())
  // the day stands above the list, so only a recent moment is worth saying again
  const minutes = (n) => (/ago|now/.test(ago(n, now)) && !/days/.test(ago(n, now)) ? `, ${ago(n, now)}` : "")
  const most14 = $derived(Math.max(1, ...m.days.map((d) => d.n)))
  const short = (d) => new Date(d + "T12:00").toLocaleDateString(undefined, { month: "short", day: "numeric" })

  let opened = null
  $effect(() => {
    const key = node?.key || null
    pane.scrollTop = 0
    if (key === opened) return
    const before = opened
    opened = key
    keepFocus(key, before)
  })
  /** What had the focus is gone when a record opens or closes: it goes to the way back, or back to the record in the list */
  async function keepFocus(key, before) {
    await tick()
    if (document.activeElement !== document.body) return
    const items = [...pane.querySelectorAll("[data-key]")]
    const next = key ? pane.querySelector("button") : items.find((item) => item.dataset.key === before)
    next?.focus({ preventScroll: !!key })
  }
</script>

<aside
  class="h-full w-[calc(var(--side)-1px)] overflow-auto px-6 pb-8 wrap-anywhere max-md:h-auto max-md:w-auto max-md:overflow-visible max-md:px-4"
  bind:this={pane}
  aria-label={node ? "Details" : "Newest memories"}
>
  {#if node}
    <button class="h-11 text-ink2 hover:text-ink" onclick={() => onpick(null)}>← Newest</button>
    {#key node.key}<div class="animate-arrive">
        <Record {node} {near} {by} onpick={(key) => onpick(key, true)} />
      </div>{/key}
  {:else if message}<p class="py-4 text-sm text-ink2">{message}</p>
  {:else}
    <div class="grid grid-cols-[1fr_auto] items-end gap-x-4 gap-y-0.5 pt-3.5 text-sm text-ink2">
      <p>{m.week} new in 7 days</p>
      <span
        class="flex h-7 w-31 items-end justify-between"
        role="img"
        aria-label="New per day, last 14 days: {m.days.map((d) => d.n).join(', ')}"
      >
        {#each m.days as d (d.day)}<i
            class="min-h-px w-1.5 bg-sky"
            title="{short(d.day)}: {d.n} new"
            style="height:{(d.n / most14) * 100}%"
          ></i>{/each}
      </span><small class="col-start-2 text-xs">{short(m.days[0].day)} to today</small>
    </div>
    {#each days as d, i (d.date)}<div class="mt-5 mb-1 flex items-baseline justify-between gap-4 text-xs text-ink2">
        <h3>{dayName(d.date)}</h3>
        <!-- the top bar says it to a screen reader, and says it to everyone when it is not so -->
        {#if i === 0 && isLive}<span aria-hidden="true">Up to date</span>{/if}
      </div>
      <ul>
        {#each d.items as n (n.key)}<li animate:flip={{ duration: ms }} in:slide={{ duration: ms }}>
            <Item
              node={n}
              said
              more="{n.project}{n.part ? `, ${n.part}` : ''}{minutes(n)}"
              isNew={fresh.has(n.key)}
              onpick={(key) => onpick(key, true)}
            />
          </li>{/each}
      </ul>{/each}
    {#if list.length > MOST}<p class="py-4 text-sm text-ink2">
        <a class="underline" href="#memories">{list.length - MOST} older ones are in Memories</a>
      </p>{/if}
  {/if}
</aside>
