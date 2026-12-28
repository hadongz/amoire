<script>
  let { items } = $props() // [{ value, of, label }]
</script>

<div class="@container">
  <dl
    class="grid grid-cols-[repeat(var(--n),minmax(0,1fr))] content-start gap-x-7 gap-y-4.5 @max-sm:grid-cols-2"
    style="--n:{items.length}"
  >
    {#each items as x (x.label)}<div>
        <dt class="text-[28px] leading-tight font-medium tabular-nums">
          {x.value}{#if x.of != null}<small class="ml-1.75 text-lg font-normal text-ink2">of {x.of}</small>{/if}
        </dt>
        <dd class="text-sm text-ink2">{x.label}</dd>
      </div>{/each}
  </dl>
</div>
