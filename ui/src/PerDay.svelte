<script>
  let { days, name = "New memories per day" } = $props() // [{ day, n }], today last
  let over = $state(null)
  const most = $derived(Math.max(1, ...days.map((d) => d.n)))
  const short = (d) => new Date(d + "T12:00").toLocaleDateString(undefined, { month: "short", day: "numeric" })
</script>

<figure class="text-xs text-ink2">
  <figcaption class="mb-2 text-sm text-ink">
    {#if over}<b class="font-medium">{over.n}</b> on {short(over.day)}{:else}{name}, last {days.length} days{/if}
  </figcaption>
  <div class="grid grid-cols-[24px_minmax(0,1fr)] leading-none">
    <span aria-hidden="true">{most}</span>
    <div
      class="flex h-24 border-b border-field"
      role="img"
      aria-label="{name}: {days
        .filter((d) => d.n)
        .map((d) => `${short(d.day)} ${d.n}`)
        .join(', ') || 'none'}"
    >
      {#each days as d (d.day)}<i
          class="group flex flex-1 items-end px-px"
          role="presentation"
          onpointerenter={() => (over = d)}
          onpointerleave={() => (over = null)}
        >
          <b
            class="mx-auto w-full max-w-6 rounded-t-[3px] bg-sky group-hover:bg-ink"
            style="height:{(d.n / most) * 100}%"
          ></b>
        </i>{/each}
    </div>
  </div>
  <p class="mt-1.25 ml-6 flex justify-between"><span>{short(days[0].day)}</span><span>today</span></p>
</figure>
