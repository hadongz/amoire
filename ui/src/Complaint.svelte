<script>
  import Item from "./Item.svelte"
  import Settle from "./Settle.svelte"
  import { STANDS, ago, claimKind, day } from "./memory.js"
  let { complaint: c, by, now, onpick } = $props()
  const LABEL = "mt-4.5 mb-1 text-xs text-ink2"
  const since = (at) => ago({ at, date: day(new Date(at)) }, now)
  const isBroken = (claim) => c.said.slice(1).some((x) => x.at >= claim.at)
  const CLAIM = { changed: "Changed", measured: "Looked at", left: "May still be wrong" }
</script>

<p class="text-xs text-ink2">{c.project}, {c.id}, {STANDS[c.state].toLowerCase()}</p>
<q class="mt-1 block font-words text-xl leading-snug [quotes:'“'_'”']">{c.last.words}</q>
<div class="mt-3"><Settle complaint={c} close="Close this complaint" reopen="Reopen this complaint" /></div>
{#if c.closed}<p class="mt-2 text-ink2">
    Closed {since(c.closed.at)}{c.closed.words
      ? ` by an agent, because you said: “${c.closed.words}”`
      : ", by you on this page"}
  </p>{/if}

<h3 class={LABEL}>{c.times > 1 ? `You said it ${c.times} times` : "You said it once"}</h3>
<ul>
  {#each c.said.toReversed() as x (x.at + x.verdict)}<li class="border-t border-line py-2">
      <p class="font-words text-md">{x.words}</p>
      <p class="text-xs text-ink2">{x.part}, {since(x.at)}</p>
      {#if by.get(x.record)}<Item node={by.get(x.record)} {onpick} />{/if}
    </li>{/each}
</ul>

<h3 class={LABEL}>What agents said they fixed</h3>
{#each c.claims.toReversed() as x, i (i)}<div class="border-t border-line py-2">
    <p class="text-xs text-ink2">
      {STANDS[claimKind(x)]}, {since(x.at)}{isBroken(x) ? ", but you said it again after this" : ""}
    </p>
    <dl>
      {#each Object.entries(CLAIM) as [field, name] (field)}<dt class="mt-1.5 text-xs text-ink2">{name}</dt>
        <dd>{x[field]}</dd>{/each}
    </dl>
  </div>{:else}<p class="text-ink2">Nothing yet.</p>{/each}
