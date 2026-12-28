<script>
  import Icon from "./Icon.svelte"
  import { mark } from "./memory.js"
  // does a good choice give good work? One mark per choice, at the mark of the work that followed
  let { choices, sel, onpick } = $props()
  const ROWS = [
    ["good", "You called it good"],
    ["bad", "You called it bad"],
    ["judge", "Not judged"],
  ]
  let over = $state(null)
  const rows = $derived(
    ROWS.map(([state, name]) => {
      const seen = {}
      const all = choices.filter((c) => c.state === state && mark(c.end) != null)
      // equal marks stand side by side, not over each other
      return {
        state,
        name,
        all: all.map((c) => ({ c, at: mark(c.end), k: (seen[mark(c.end)] = (seen[mark(c.end)] ?? -1) + 1) })),
      }
    }),
  )
</script>

<figure>
  <figcaption class="mb-1.5 truncate text-sm">
    {#if over}<b class="font-medium">{mark(over.end)}</b> {over.choosing}{:else}How good was the work after each choice?{/if}
  </figcaption>
  {#each rows as r (r.state)}<div class="grid grid-cols-[132px_minmax(0,1fr)] items-center text-xs text-ink2">
      <span>{r.name}</span>
      <div
        class="relative mr-9 ml-3.5 h-9 bg-[linear-gradient(var(--color-line),var(--color-line))] bg-size-[100%_1px] bg-center bg-no-repeat"
      >
        {#if !r.all.length}<em class="absolute top-2 bg-ground pr-2 not-italic">none yet</em>{/if}
        {#each r.all as { c, at, k } (c.key)}<button
            style="left:calc({at * 10}% + {k * 16}px)"
            class={[
              "absolute top-1 -ml-3.5 grid size-7 place-items-center hover:bg-raise",
              c.key === sel && "bg-raise",
            ]}
            aria-label="{c.choosing}: the work {at} of 10"
            onclick={() => onpick(c.key)}
            onpointerenter={() => (over = c)}
            onpointerleave={() => (over = null)}
            onfocus={() => (over = c)}
            onblur={() => (over = null)}
          >
            <Icon node={c.end} />
          </button>{/each}
      </div>
    </div>{/each}
  <div class="grid grid-cols-[132px_minmax(0,1fr)] items-center text-xs text-ink2" aria-hidden="true">
    <span>Mark of the work</span>
    <div class="relative mr-9 ml-3.5 h-4.5">
      <i class="absolute -translate-x-1/2 not-italic tabular-nums" style="left:0">0</i><i
        class="absolute -translate-x-1/2 not-italic tabular-nums"
        style="left:50%"
      >
        5
      </i><i class="absolute -translate-x-1/2 not-italic tabular-nums" style="left:100%">10</i>
    </div>
  </div>
</figure>
