<script>
  let { label, options, value = $bindable() } = $props() // options: [[value, name, count]]
</script>

<div class="mt-5 flex flex-wrap gap-x-5" role="group" aria-label={label}>
  {#each options as [k, name, n] (k)}<button
      class="h-11 min-w-11 whitespace-nowrap text-ink2 hover:text-ink aria-pressed:text-ink aria-pressed:shadow-underline"
      aria-pressed={value === k}
      onclick={() => (value = k)}
    >
      {name} <b class="font-normal tabular-nums">{n}</b>
    </button>{/each}
</div>
