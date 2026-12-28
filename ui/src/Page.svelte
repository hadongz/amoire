<script>
  import { tick } from "svelte"
  // a full-screen page: its list, and beside it what is open. On a phone the open one takes the place of the list
  let { title, finding, sel, onclose, back, onback, children, detail } = $props()
  const WAY = "h-11 min-w-11 truncate hover:text-ink focus-visible:-outline-offset-2"
  let list = $state()
  let side = $state()
  let opened = null
  let scrolled = 0
  let height = null // of the picked row on the screen, before the list gets narrower or wider
  const rowOf = (key) => [...(list?.querySelectorAll("tbody [data-key]") || [])].find((x) => x.dataset.key === key)
  // before the page changes: on a phone the list goes away, and its place would be lost
  $effect.pre(() => {
    if (sel && !opened) scrolled = scrollY
    height = rowOf(sel || opened)?.getBoundingClientRect().top ?? null
  })
  $effect(() => {
    const key = sel
    if (key === opened) return
    const before = opened
    opened = key
    keepPlace(key, before)
  })
  /** What had the focus may be gone: it goes to the way back, or to the row that was open */
  async function keepPlace(key, before) {
    await tick()
    side?.scrollTo(0, 0)
    const picked = height == null ? null : rowOf(key || before)
    if (picked) list.scrollTop += picked.getBoundingClientRect().top - height // it stays under the pointer
    if (getComputedStyle(list).display === "none") scrollTo(0, 0)
    else if (!key) scrollTo(0, scrolled)
    if (document.activeElement !== document.body && side?.contains(document.activeElement) !== false) return
    if (key && document.activeElement !== document.body) return
    const row = [...list.querySelectorAll("[data-key]")].find((x) => x.dataset.key === before)
    ;(key ? side?.querySelector("button") : row)?.focus({ preventScroll: true })
  }
</script>

<main
  class={[
    "grid min-h-0 max-md:block",
    sel ? "grid-cols-[minmax(0,1fr)_minmax(0,clamp(400px,42vw,680px))]" : "grid-cols-1",
  ]}
>
  <section
    class={[
      "min-h-0 overflow-auto px-6 pb-10 [view-transition-name:content] max-md:overflow-visible max-md:px-4",
      sel && "max-md:hidden",
    ]}
    bind:this={list}
  >
    <div class="@container">
      <h2 class="mt-2.5 text-[27px] leading-tight font-medium">{title}</h2>
      {#if finding}<p class="mt-1 max-w-[72ch] text-md text-ink2">{finding}</p>{/if}
      {@render children()}
    </div>
  </section>
  {#if sel}<aside
      class="min-h-0 overflow-auto border-l border-line bg-ground px-6 pb-10 wrap-anywhere [view-transition-name:beside] max-md:overflow-visible max-md:border-0 max-md:px-4"
      bind:this={side}
      aria-label="Details"
    >
      <div class="sticky top-0 z-1 flex gap-4 bg-ground text-ink2">
        {#if back}<button class={WAY} onclick={onback}>← {back}</button>{/if}<button
          class={[WAY, "ml-auto flex-none text-right"]}
          onclick={onclose}
        >
          Close
        </button>
      </div>
      {@render detail()}
    </aside>{/if}
</main>
