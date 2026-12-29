<script>
  // closes a complaint or opens it again. The page then hears of it like of any save
  let { complaint: c, close = "Close", reopen = "Reopen", isPlain = false } = $props()
  let busy = $state(false)
  let trouble = $state("")
  async function settle() {
    busy = true
    trouble = ""
    try {
      const reply = await fetch("/api/complaint", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ project: c.project, complaint: c.id, closed: !c.closed }),
      })
      if (!reply.ok) throw new Error((await reply.json()).error)
    } catch (e) {
      trouble = String(e.message || e)
    } finally {
      busy = false
    }
  }
  const name = $derived(c.closed ? reopen : close)
</script>

<button
  class={[
    "disabled:opacity-50",
    isPlain
      ? "-my-2.75 h-11 min-w-11 text-right text-ink hover:underline"
      : "min-h-11 border border-line px-3.5 text-ink2 hover:bg-raise hover:text-ink",
  ]}
  disabled={busy}
  aria-label="{name}: {c.last.words}"
  onclick={(e) => {
    e.stopPropagation() // in a list, a click on the row opens it
    settle()
  }}
>
  {name}
</button>
{#if trouble}<p class="text-xs whitespace-normal text-ink2" role="alert">That did not work: {trouble}</p>{/if}
