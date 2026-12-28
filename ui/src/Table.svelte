<script>
  // cols: [{ id, name, sort(a, b), none(row), number, room }]. room: from which width of the page on it is shown
  let { cols, rows, cell, sel, onpick, first, empty } = $props()
  const NUMBER = "text-right whitespace-nowrap tabular-nums"
  const ROOM = { wide: "@max-lg:hidden", middle: "@max-sm:hidden" }
  // svelte-ignore state_referenced_locally
  let by = $state(first)
  let down = $state(true)
  const sorted = $derived.by(() => {
    const col = cols.find((c) => c.id === by)
    const none = (row) => (col.none?.(row) ? 1 : 0) // rows without a value stay at the end either way
    return [...rows].sort((a, b) => none(a) - none(b) || (none(a) ? 0 : (down ? -1 : 1) * col.sort(a, b)))
  })
  function order(col) {
    if (by === col.id) down = !down
    else {
      by = col.id
      down = !!col.number
    }
  }
</script>

{#if rows.length}<table class="w-full text-sm">
    <thead>
      <tr>
        {#each cols as c (c.id)}<th
            class={[
              "sticky top-0 z-1 bg-ground px-3 py-px text-xs font-normal shadow-[inset_0_-1px_var(--color-line)] first:pl-0",
              by === c.id ? "text-ink" : "text-ink2",
              c.number ? NUMBER : "text-left",
              ROOM[c.room],
            ]}
            aria-sort={by === c.id ? (down ? "descending" : "ascending") : "none"}
          >
            <button class="h-11 min-w-11 whitespace-nowrap hover:text-ink" onclick={() => order(c)}>
              {c.name}<i class="inline-block w-3.5 text-center not-italic">{by === c.id ? (down ? "↓" : "↑") : ""}</i>
            </button>
          </th>{/each}
      </tr>
    </thead>
    <tbody>
      {#each sorted as row (row.key)}<tr
          class={["cursor-pointer hover:bg-raise", row.key === sel && "bg-raise"]}
          onclick={() => onpick(row.key)}
        >
          {#each cols as c, i (c.id)}<td
              class={[
                "border-b border-line px-3 py-2.75 align-top text-ink2 first:pl-0",
                c.number && NUMBER,
                ROOM[c.room],
                c.room === "wide" && "max-w-65 truncate",
              ]}
            >
              {#if i}{@render cell(row, c.id)}{:else}<button
                  class="-my-2.75 flex w-full gap-2.25 py-2.75 text-base leading-[1.4] text-ink wrap-anywhere [&>svg]:mt-1"
                  data-key={row.key}
                  onclick={(e) => {
                    e.stopPropagation()
                    onpick(row.key)
                  }}
                >
                  {@render cell(row, c.id)}
                </button>{/if}
            </td>{/each}
        </tr>{/each}
    </tbody>
  </table>{:else}<p class="py-6 text-ink2">{empty}</p>{/if}
