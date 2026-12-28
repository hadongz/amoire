<script>
  import { tone } from "./memory.js"
  let { node, size = 14 } = $props()
  const colour = $derived(`var(--color-${tone(node)})`)
</script>

<!-- the same shapes as in the galaxy, see paint.js -->
<svg
  class="flex-none fill-current"
  width={size}
  height={size}
  viewBox="-8 -8 16 16"
  aria-hidden="true"
  style="color:{colour}"
>
  {#if node.group === "verdict" && node.went === "wrong"}<path
      d="M-4.4 -4.4L4.4 4.4M4.4 -4.4L-4.4 4.4"
      class="stroke-current stroke-[3.2]"
    />
  {:else if node.group === "verdict" && node.went !== "right"}<rect
      x="-4"
      y="-4"
      width="8"
      height="8"
      class="fill-none stroke-current stroke-[2.4]"
    />
  {:else if node.group === "verdict"}<rect x="-5" y="-5" width="10" height="10" />
  {:else if node.group === "fact"}<path d="M0 -5.6L5.4 4.2H-5.4Z" />
  {:else}<circle r="5" />{/if}
</svg>
