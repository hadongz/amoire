<script>
  import Item from "./Item.svelte"
  import { ago, day } from "./memory.js"
  let { choice: c, now, onpick } = $props()
  let trouble = $state("")
  const LABEL = "mt-4.5 mb-1 text-xs text-ink2"
  /** Saves what the user says of a choice; a click on what is already set takes it back. The page then hears of it like of any save */
  async function rate(was) {
    trouble = ""
    try {
      const reply = await fetch("/api/rate", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ project: c.project, choice: c.id, was: c.was === was ? "" : was }),
      })
      if (!reply.ok) throw new Error((await reply.json()).error)
    } catch (e) {
      trouble = String(e.message || e)
    }
  }
</script>

<p class="text-xs text-ink2">{c.project}, {c.id}, {ago({ at: c.at, date: day(new Date(c.at)) }, now)}</p>
<div class="grid grid-cols-[repeat(auto-fit,minmax(190px,1fr))] gap-x-7">
  <div>
    <h3 class={LABEL}>Asked about</h3>
    <p>{c.choosing}</p>
  </div>
  <div>
    <h3 class={LABEL}>Or instead</h3>
    <p>{c.instead}</p>
  </div>
</div>
<h3 class={LABEL}>Did{c.took ? `, ${c.took}` : ""}</h3>
<p class={{ "text-ink2": !c.end?.chose }}>{c.end?.chose || "Not said which way it went."}</p>

<h3 class={LABEL}>The work that followed</h3>
{#if c.end}<Item node={c.end} {onpick} said />
  {#if c.end.gist}<p class="pl-6 text-ink2">{c.end.gist}</p>{/if}{:else}<p class="text-ink2">
    {c.closed ? "Closed without a verdict." : c.verdict ? "Its verdict is no longer shown." : "No verdict yet."}
  </p>{/if}

<h3 class={LABEL} id="rate">The choice itself</h3>
<p class={{ "text-ink2": !c.was }}>
  {c.was ? `You called it ${c.was}${c.why ? `: ${c.why}` : "."}` : "Not judged. The mark above is for the work."}
</p>
<div class="my-2 flex flex-wrap gap-2" role="group" aria-labelledby="rate">
  {#each ["good", "bad"] as was}<button
      class="min-h-11 border border-line px-3.5 text-ink2 hover:bg-raise aria-pressed:border-lesson aria-pressed:text-ink aria-pressed:shadow-underline"
      aria-pressed={c.was === was}
      onclick={() => rate(was)}
    >
      {was === "good" ? "Good choice" : "Bad choice"}
    </button>{/each}
</div>
{#if !c.was}<p class="text-xs text-ink2">
    With the same skill, would the other way have cost you less? Then it was bad.
  </p>{/if}
{#if trouble}<p class="text-xs text-ink2" role="alert">That did not work: {trouble}</p>{/if}

<h3 class={LABEL}>Past cases the agent was shown</h3>
{#if c.cases.length}<ul>
    {#each c.cases as n (n.key)}<li><Item node={n} {onpick} /></li>{/each}
  </ul>{:else}<p class="text-ink2">None was similar.</p>{/if}
