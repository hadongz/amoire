<script>
  import { flip } from "svelte/animate"
  import { slide } from "svelte/transition"
  import { tick } from "svelte"
  import Icon from "./Icon.svelte"
  import Scan from "./Scan.svelte"
  import Scores from "./Scores.svelte"
  import { ago, day, newer, when } from "./memory.js"
  let {
    tab = $bindable(),
    pane = $bindable(),
    list,
    m,
    asked,
    ranks,
    traits,
    verdicts,
    node,
    near,
    fresh,
    message,
    now,
    project,
    by,
    onpick,
  } = $props()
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
  const days = $derived.by(() => {
    const out = []
    for (const n of list.slice(0, MOST)) {
      if (out.at(-1)?.date !== n.date) out.push({ date: n.date, items: [] })
      out.at(-1).items.push(n)
    }
    return out
  })
  const dayName = (date) => ago({ date }, now).replace(/^./, (letter) => letter.toUpperCase())
  // the day stands above the list, so only a recent moment is worth saying again
  const minutes = (n) => (/ago|now/.test(ago(n, now)) && !/days/.test(ago(n, now)) ? ago(n, now) : "")
  const uses = $derived(m.helped + m.misled)
  const most14 = $derived(Math.max(1, ...m.days.map((d) => d.n)))
  const short = (d) => new Date(d + "T12:00").toLocaleDateString(undefined, { month: "short", day: "numeric" })

  let found = $state.raw(null) // the last scan, kept while a record is open
  let opened = null
  $effect(() => {
    const key = node?.key || null
    pane.scrollTop = 0
    if (key === opened) return
    const before = opened
    opened = key
    keepFocus(key, before)
  })
  /** What had the focus is gone when a record opens or closes: it goes to the way back, or back to the record in the list */
  async function keepFocus(key, before) {
    await tick()
    if (document.activeElement !== document.body) return
    const items = [...pane.querySelectorAll("[data-key]")]
    const next = key ? pane.querySelector(".back") : items.find((item) => item.dataset.key === before)
    next?.focus({ preventScroll: !!key })
  }
</script>

{#snippet item(n, full)}
  <button class="item" data-key={n.key} onclick={() => onpick(n.key, true)}
    ><Icon node={n} /><span
      ><b>{n.title}</b>{#if full && n.said}<q>{n.said}</q>{/if}{#if full}<small
          >{n.project}{n.part ? `, ${n.part}` : ""}{#if minutes(n)}, <time>{minutes(n)}</time>{/if}</small
        >{/if}</span
    >{#if fresh.has(n.key)}<em>New</em>{:else if full}{@render mark(n)}{/if}</button
  >
{/snippet}

{#snippet mark(n)}
  {#if n.score != null}<strong>{n.score}</strong>{:else if n.felt != null}<strong title="Read from your reply"
      >~{n.felt}</strong
    >{/if}
{/snippet}

{#snippet past(n)}
  <button class="item" data-key={n.key} onclick={() => onpick(n.key, true)}
    ><Icon node={n} /><span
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
    <div class="kind">
      <Icon {node} />{node.kind}{WENT[node.went] ? ` that ${WENT[node.went]}` : ""}, {node.project}{node.part
        ? `, ${node.part}`
        : ""}
    </div>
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
      {#each ["Latest", "Lessons", "Choices", "Scores", "Scan"] as t}<button
          aria-pressed={tab === t}
          onclick={() => {
            tab = t
            pane.scrollTop = 0
          }}
          >{t}{#if t === "Latest" && fresh.size}<span>{fresh.size}<i class="sr"> new</i></span>{/if}</button
        >{/each}
    </div>
    {#if tab === "Scan"}<Scan bind:found {project} {by} {past} {item} />
    {:else if message && tab !== "Choices"}<p class="none">{message}</p>
    {:else if tab === "Latest"}
      <div class="days">
        <p>{m.week} new in 7 days</p>
        <span role="img" aria-label="New per day, last 14 days: {m.days.map((d) => d.n).join(', ')}"
          >{#each m.days as d (d.day)}<i title="{short(d.day)}: {d.n} new" style="height:{(d.n / most14) * 100}%"
            ></i>{/each}</span
        ><small>{short(m.days[0].day)} to today</small>
      </div>
      {#each days as d (d.date)}<h3>{dayName(d.date)}</h3>
        <ul>
          {#each d.items as n (n.key)}<li animate:flip={{ duration: ms }} in:slide={{ duration: ms }}>
              {@render item(n, true)}
            </li>{/each}
        </ul>{/each}
      {#if list.length > MOST}<p class="none">{list.length - MOST} older ones. The table has them all.</p>{/if}
    {:else if tab === "Lessons"}
      {#if uses}<h2 class="finding">Agents say lessons helped in {m.helped} of {uses} uses</h2>
        <div class="bar whole" aria-hidden="true">
          <i style="flex:{m.helped}"></i><i class="bad" style="flex:{m.misled}"></i>
        </div>
        <p class="hint">
          They misled {m.misled === 1 ? "once" : `${m.misled} times`}. {m.waiting} of {m.lessons} lessons have no result yet.
          Best results first; the order doesn't change what agents are shown.
        </p>{/if}
      <ul>
        {#each ranks.ranked as x (x.node.key)}<li animate:flip={{ duration: ms }}>
            <button class="item" data-key={x.node.key} onclick={() => onpick(x.node.key, true)}
              ><Icon node={x.node} /><span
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
    {:else if tab === "Scores"}
      <Scores {m} {verdicts} sel={node?.key} onpick={(key) => onpick(key, true)} />
    {:else}
      <p class="hint">Before a costly step, an agent should look at how similar choices ended.</p>
      {#if asked.sessions}<p class="sum">
          <b>{asked.recalled} of {asked.sessions}</b> sessions called recall{#if asked.hooks}. A hook added lessons
            {asked.hooks} {asked.hooks === 1 ? "time" : "times"}{/if}{#if asked.right + asked.wrong}. Afterwards {asked.right}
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
                {c.closed
                  ? "Closed without a verdict."
                  : c.verdict
                    ? "Its verdict is no longer shown."
                    : "No verdict yet."}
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
    min-width: min-content;
    overflow: auto;
    padding: 0 24px 32px;
    overflow-wrap: anywhere;
  }
  .tabs {
    position: sticky;
    top: 0;
    z-index: 1;
    display: flex;
    gap: 22px;
    background: var(--ground);
  }
  .tabs button {
    min-width: 44px;
    height: 44px;
    color: var(--ink2);
    white-space: nowrap;
    flex-shrink: 0;
  }
  .tabs button:hover {
    color: var(--ink);
  }
  .tabs button[aria-pressed="true"] {
    color: var(--ink);
    box-shadow: inset 0 -2px var(--lesson);
  }
  .tabs span {
    margin-left: 5px;
    font-weight: 500;
    color: var(--lesson);
  }
  h2 {
    font-size: 23px;
    line-height: 1.2;
    font-weight: 500;
    margin: 8px 0 6px;
  }
  h3 {
    font-size: 13px;
    font-weight: 400;
    color: var(--ink2);
    margin: 20px 0 4px;
  }
  .item {
    display: flex;
    gap: 10px;
    width: calc(100% + 24px);
    margin-inline: -12px;
    padding: 9px 12px;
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
    font-weight: 400;
    line-height: 1.35;
  }
  .item small {
    font-size: 13px;
    color: var(--ink2);
  }
  time {
    white-space: nowrap;
  }
  .item strong {
    font-size: 17px;
    font-weight: 400;
    line-height: 1.25;
    font-variant-numeric: tabular-nums;
  }
  .item em {
    font-style: normal;
    font-size: 13px;
    font-weight: 500;
    line-height: 1.6;
    color: var(--lesson);
  }
  q {
    display: -webkit-box;
    -webkit-box-orient: vertical;
    -webkit-line-clamp: 2;
    line-clamp: 2;
    overflow: hidden;
    margin: 1px 0 2px;
    font: 16px/1.35 var(--words);
    quotes: "“" "”";
  }
  .item .bar {
    display: flex;
    gap: 2px;
    height: 5px;
    margin: 6px 0 3px;
  }
  .finding {
    margin-top: 16px;
  }
  .whole {
    display: flex;
    gap: 2px;
    height: 6px;
    margin-top: 12px;
  }
  .days {
    display: grid;
    grid-template-columns: 1fr auto;
    align-items: end;
    gap: 2px 16px;
    padding-top: 14px;
    color: var(--ink2);
    font-size: 14px;
  }
  .days small {
    grid-column: 2;
    font-size: 13px;
  }
  .days span {
    display: flex;
    align-items: flex-end;
    justify-content: space-between;
    width: 124px;
    height: 28px;
  }
  .days i {
    width: 6px;
    min-height: 1px;
    background: var(--sky);
  }
  .bar i {
    background: var(--lesson);
  }
  .bar i.bad {
    background: var(--wrong);
  }
  .hint,
  .sum {
    padding-top: 14px;
    color: var(--ink2);
    font-size: 14px;
  }
  .sum b {
    color: var(--ink);
    font-weight: 500;
  }
  .choice {
    margin-top: 20px;
    padding-top: 16px;
    border-top: 1px solid var(--line);
  }
  .choice > small,
  .open {
    color: var(--ink2);
  }
  .choice > small {
    font-size: 13px;
  }
  .choice h3 {
    margin-top: 12px;
  }
  .back {
    height: 44px;
    color: var(--ink2);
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
  .kind {
    margin-top: 8px;
  }
  .meta {
    justify-content: space-between;
    margin-bottom: 16px;
  }
  .none {
    padding: 16px 0;
  }
  blockquote {
    margin: 0 0 18px;
    font: 24px/1.32 var(--words);
    white-space: pre-line;
  }
  blockquote::before {
    content: "“";
  }
  blockquote::after {
    content: "”";
  }
  @media (max-width: 900px) {
    aside {
      height: auto;
      min-width: 0;
      overflow: visible;
      border-left: 0;
      padding-inline: 16px;
    }
    .tabs {
      flex-wrap: wrap;
      row-gap: 0;
    }
  }
</style>
