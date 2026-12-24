<script>
  let { group, core = false, size = 14 } = $props()
</script>
<svg width={size} height={size} viewBox="-8 -8 16 16" aria-hidden="true" style="flex:none;fill:var(--{group})">
  {#if group === "verdict"}<rect x="-4.6" y="-4.6" width="9.2" height="9.2" rx="2.2" />
  {:else if group === "fact"}<path d="M0 -5.6L5.4 4.2H-5.4Z" stroke="var(--fact)" stroke-width="1.5" stroke-linejoin="round" />
  {:else}<circle r="5" />{/if}
  {#if core}<circle r="7.2" fill="none" stroke="var(--ink)" stroke-width="1.2" />{/if}
</svg>
