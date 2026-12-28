<script>
  import Icon from "./Icon.svelte"
  import { marked } from "./memory.js"
  let { node, onpick, said = false, more = "", isNew = false } = $props()
</script>

<button
  class="-mx-3 flex w-[calc(100%+24px)] items-start gap-2.5 px-3 py-2.25 hover:bg-raise [&>svg]:mt-1"
  data-key={node.key}
  onclick={() => onpick(node.key)}
>
  <Icon {node} /><span class="flex-1">
    <b class="block leading-snug font-normal">{node.title}</b>{#if said && node.said}<q
        class="mt-px mb-0.5 line-clamp-2 font-words text-md leading-snug [quotes:'“'_'”']"
      >
        {node.said}
      </q>{/if}{#if more}<small class="text-xs text-ink2">{more}</small>{/if}
  </span>{#if isNew}<em class="text-xs leading-[1.6] font-medium text-lesson not-italic">
      New
    </em>{:else if node.score != null || node.felt != null}<strong
      class="text-lg leading-[1.25] font-normal tabular-nums"
      title={node.score != null ? "Your score" : "Read from your reply"}
    >
      {marked(node).replace(" of 10", "")}
    </strong>{/if}
</button>
