<script>
  import { flip } from "svelte/animate"
  import { slide } from "svelte/transition"
  import Icon from "./Icon.svelte"
  import { ago, day, newer, when } from "./memory.js"
  let { list, asked, ranks, traits, node, near, fresh, many, now, onpick } = $props()
  let tab = $state("Latest")
  const most = $derived(Math.max(1, ...ranks.ranked.map((x) => x.uses)))
  const MOST = 60
  const ms = matchMedia("(prefers-reduced-motion: reduce)").matches ? 0 : 350
  const WORDS = {
    PROVEN_BY: ["Comes from", "Taught"],
    ABOUT: ["About", "Mentioned by"],
    HELPS: ["Helps", "Helped by"],
    AGAINST: ["Pulls against", "Pulls against"],
    REPLACES: ["Replaces", "Replaced by"],
    MISSED_BY: ["Missed by", "Missed"],
    HELPED_BY: ["Helped by", "Helped"],
    MISLED_BY: ["Misled by", "Misled"],
    SEEN_IN: ["Seen in", "Shows how you react"],
    CORRECTS: ["Corrects", "Corrected since by"],
  }
  const sets = $derived.by(() => {
    const m = new Map()
    for (const x of node ? near.get(node.key) : []) {
      if (!x.real) continue
      const t = (WORDS[x.rel] || [x.rel.toLowerCase().replaceAll("_", " "), "Linked from"])[x.back]
      m.has(t) || m.set(t, [])
      m.get(t).push(x.node)
    }
    return [...m].map(([t, ns]) => [t, ns.sort(newer)])
  })
  const parts = $derived(
    node
      ? [
          ["What was chosen in the end", node.chose],
          ["Lesson", node.lesson],
          ["Question to ask", node.ask],
          ["Check of the finished work", node.check],
          ["Your score", node.score],
          [
            "No score given, read from your reply as",
            node.felt != null ? `${node.felt} of 10: ${node.felt_why || ""}` : null,
          ],
          ["For other projects", node.general ? `${node.general} Holds when: ${node.when}` : null],
          ["Stays in this project", node.only_here],
          ["Status", node.status],
        ].filter((p) => p[1] != null && p[1] !== "")
      : [],
  )
  const WENT = { right: "went right", wrong: "went wrong" }
  const since = (c) => ago({ at: c.at, date: day(new Date(c.at)) }, now)
  let pane
  $effect(() => {
    node?.key
    pane.scrollTop = 0
  })
</script>

{#snippet item(n, extra)}
  <button class="item" onclick={() => onpick(n.key, true)}
    ><Icon group={n.group} /><span
      ><b>{n.title}</b>{#if extra}<small>{n.project}{n.part ? `, ${n.part}` : ""}</small>{/if}</span
    >{#if extra}<time class={{ new: fresh.has(n.key) }}>{fresh.has(n.key) ? "New" : ago(n, now)}</time>{/if}</button
  >
{/snippet}

{#snippet past(n)}
  <button class="item" onclick={() => onpick(n.key, true)}
    ><Icon group={n.group} /><span
      ><b>{n.title}</b><small
        >{WENT[n.went] || "in between"}{(n.score ?? n.felt) != null
          ? `, ${n.score != null ? "" : "~"}${n.score ?? n.felt} of 10`
          : ""}</small
      ></span
    ></button
  >
{/snippet}

<aside bind:this={pane}>
  {#if node}
    <button class="back" onclick={() => onpick(null)}>← {tab}</button>
    <div class="kind"><Icon group={node.group} />{node.kind}, {node.project}{node.part ? `, ${node.part}` : ""}</div>
    <h2>{node.title}</h2>
    <p class="meta">{when(node)} <span>{node.id}</span></p>
    {#if node.said}<blockquote>{node.said}</blockquote>{/if}
    {#if node.what && node.what !== node.title}<p>{node.what}</p>{/if}
    {#each parts as [t, x]}<h3>{t}</h3>
      <p>{x}</p>{/each}
    {#each sets as [t, ns]}<h3>{t}</h3>
      <ul>
        {#each ns as n (n.key)}<li>{@render item(n)}</li>{/each}
      </ul>{/each}
  {:else}
    <div class="tabs" role="group" aria-label="Side bar">
      {#each ["Latest", "Lessons", "Choices"] as t}<button
          aria-pressed={tab === t}
          onclick={() => {
            tab = t
            pane.scrollTop = 0
          }}
          >{t}{#if t === "Latest" && fresh.size}<span>{fresh.size}<i class="sr"> new</i></span>{/if}</button
        >{/each}
    </div>
    {#if tab === "Latest"}
      <ul class="feed">
        {#each list.slice(0, MOST) as n (n.key)}<li animate:flip={{ duration: ms }} in:slide={{ duration: ms }}>
            {@render item(n, true)}
          </li>{:else}<li class="none">
            {many ? "No memory matches." : "Nothing is saved yet. Memories appear here once a session saves one."}
          </li>{/each}
      </ul>
      {#if list.length > MOST}<p class="none">{list.length - MOST} older ones. The table has them all.</p>{/if}
    {:else if tab === "Lessons"}
      {#if ranks.ranked.length}<p class="hint">
          Best results first. For you to see: they don't change what agents are shown.
        </p>{/if}
      <ul>
        {#each ranks.ranked as x (x.node.key)}<li animate:flip={{ duration: ms }}>
            <button class="item" onclick={() => onpick(x.node.key, true)}
              ><Icon group={x.node.group} /><span
                ><b>{x.node.title}</b>
                <span class="bar" aria-hidden="true"
                  ><i style="width:{(x.helped / most) * 100}%"></i><i
                    class="bad"
                    style="width:{(x.misled / most) * 100}%"
                  ></i></span
                >
                <small
                  >{x.helped ? `helped ${x.helped}` : ""}{x.helped && x.misled ? ", " : ""}{x.misled
                    ? `misled ${x.misled}`
                    : ""} · {x.node.project}</small
                ></span
              ></button
            >
          </li>{:else}<li class="none">
            No lesson has a result yet. Agents save one when you judge work that followed it.
          </li>{/each}
      </ul>
      {#if ranks.waiting.length}<h3>No result yet ({ranks.waiting.length})</h3>
        <ul>
          {#each ranks.waiting as n (n.key)}<li>{@render item(n, true)}</li>{/each}
        </ul>{/if}
      {#if traits.length}<h3>How you tend to react</h3>
        <ul>
          {#each traits as n (n.key)}<li>{@render item(n)}</li>{/each}
        </ul>{/if}
    {:else}
      <p class="hint">Before a costly step, an agent should look at how similar choices ended.</p>
      {#if asked.sessions}<p class="sum">
          <b>{asked.asked} of {asked.sessions}</b> sessions asked{#if asked.right + asked.wrong}. Afterwards {asked.right}
            went right, {asked.wrong} went wrong{/if}
        </p>{/if}
      <ul>
        {#each asked.list as c (c.key)}<li class="choice">
            <small>{c.project}, {since(c)}</small>
            <h3>Was about to</h3>
            <p>{c.choosing}</p>
            <h3>Could also</h3>
            <p>{c.instead}</p>
            <h3>Saw these past cases</h3>
            {#if c.cases.length}<ul>
                {#each c.cases as n (n.key)}<li>{@render past(n)}</li>{/each}
              </ul>{:else}<p>None was similar.</p>{/if}
            <h3>Did in the end</h3>
            {#if c.end}<p>{c.end.chose || "Not said."}</p>
              {@render past(c.end)}{:else}<p class="open">
                {c.verdict ? "Its verdict is no longer shown." : "You have not judged it yet."}
              </p>{/if}
          </li>{:else}<li class="none">
            {asked.sessions
              ? "No choice to show. Agents were at work, but none asked."
              : "No agent has asked yet. This counts from the first new session on."}
          </li>{/each}
      </ul>
    {/if}
  {/if}
</aside>

<style>
  aside {
    height: 100%;
    overflow: auto;
    padding: 18px 20px 28px;
    border-left: 1px solid var(--line);
    overflow-wrap: anywhere;
  }
  h2 {
    font-size: 20px;
    line-height: 1.25;
    font-weight: 640;
    letter-spacing: -0.01em;
    margin: 6px 0 4px;
  }
  .tabs {
    display: flex;
    gap: 2px;
    padding: 3px;
    margin-bottom: 10px;
    border-radius: 12px;
    background: var(--raise);
  }
  .tabs button {
    flex: 1;
    height: 30px;
    border-radius: 9px;
    text-align: center;
    color: var(--ink2);
  }
  .tabs button[aria-pressed="true"] {
    background: var(--ground);
    color: var(--ink);
    font-weight: 550;
  }
  .tabs span {
    margin-left: 6px;
    padding: 0 6px;
    border-radius: 99px;
    background: var(--ink);
    color: var(--ground);
    font-size: 12px;
    font-weight: 600;
  }
  .hint {
    font-size: 13px;
    color: var(--ink2);
    margin-bottom: 6px;
  }
  .item .bar {
    display: flex;
    gap: 2px;
    height: 6px;
    margin: 6px 0 3px;
  }
  .bar i {
    border-radius: 3px;
    background: var(--lesson);
  }
  .bar i.bad {
    background: var(--hub);
  }
  .sum {
    padding: 2px 0 8px;
  }
  .sum b {
    font-weight: 620;
  }
  .choice {
    padding: 14px 0 12px;
    border-top: 1px solid var(--line);
  }
  .choice > small {
    font-size: 13px;
    color: var(--ink2);
  }
  .choice h3 {
    margin-top: 10px;
  }
  .open {
    color: var(--ink2);
  }
  h3 {
    font-size: 13px;
    font-weight: 550;
    color: var(--ink2);
    margin: 18px 0 3px;
  }
  .item {
    display: flex;
    gap: 10px;
    width: calc(100% + 20px);
    margin-inline: -10px;
    padding: 8px 10px;
    border-radius: 10px;
    align-items: flex-start;
  }
  .item:hover {
    background: var(--raise);
  }
  .item > :global(svg) {
    margin-top: 4px;
  }
  .item span {
    flex: 1;
  }
  .item b {
    display: block;
    font-weight: 500;
    line-height: 1.35;
  }
  .item small {
    font-size: 13px;
    color: var(--ink2);
  }
  time {
    font-size: 13px;
    color: var(--ink2);
    white-space: nowrap;
  }
  time.new {
    padding: 0 8px;
    border-radius: 99px;
    background: var(--ink);
    color: var(--ground);
    font-weight: 600;
  }
  .back {
    font-weight: 550;
    color: var(--ink2);
    padding: 2px 0 14px;
  }
  .back:hover {
    color: var(--ink);
  }
  .kind,
  .meta,
  .none {
    display: flex;
    gap: 7px;
    align-items: center;
    font-size: 13px;
    color: var(--ink2);
  }
  .meta {
    justify-content: space-between;
    margin-bottom: 14px;
  }
  .none {
    padding: 8px 0;
  }
  blockquote {
    font-size: 18px;
    line-height: 1.4;
    padding: 14px 16px;
    margin: 0 0 14px;
    border-radius: 12px;
    background: var(--raise);
    white-space: pre-line;
  }
  @media (max-width: 900px) {
    aside {
      height: auto;
      border-left: 0;
      border-top: 1px solid var(--line);
      padding-inline: 16px;
    }
  }
</style>
