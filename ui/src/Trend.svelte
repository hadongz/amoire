<script>
  let { verdicts, sel, onpick } = $props()
  let W = $state(400)
  let at = $state(null)
  const H = 84
  const T = 8
  const B = 8
  const L = 22
  const R = 10
  const x = (i) => L + (verdicts.length < 2 ? 0.5 : i / (verdicts.length - 1)) * (W - L - R)
  const y = (v) => T + (1 - v / 10) * (H - T - B)
  const path = $derived(
    verdicts
      .map((v, i) =>
        v.avg == null ? "" : `${i && verdicts[i - 1].avg != null ? "L" : "M"}${x(i).toFixed(1)} ${y(v.avg).toFixed(1)}`,
      )
      .join(""),
  )
  const v = $derived(at == null ? null : verdicts[at])
  function move(e) {
    const r = e.currentTarget.getBoundingClientRect()
    at = Math.max(
      0,
      Math.min(verdicts.length - 1, Math.round(((e.clientX - r.left - L) / (W - L - R)) * (verdicts.length - 1) || 0)),
    )
  }
  function key(e) {
    const d = { ArrowLeft: -1, ArrowRight: 1 }[e.key]
    if (d) {
      e.preventDefault()
      at = Math.max(0, Math.min(verdicts.length - 1, (at ?? verdicts.length) + d))
    }
    if (e.key === "Enter" && v) onpick(v.node.key)
  }
</script>

<div class="head">
  <h2>Verdicts over time</h2>
  {#if v}<span class="now"><b>{v.mark}</b> {v.given ? "your score" : "read by the agent"}, {v.node.title}</span>
  {:else if verdicts.length}<ul>
      <li><i class="dot"></i>Your score</li>
      <li><i class="dot open"></i>Read by the agent</li>
      <li><i class="line"></i>Average of 5</li>
    </ul>{/if}
</div>
<div class="plot" bind:clientWidth={W}>
  {#if verdicts.length}
    <!-- svelte-ignore a11y_no_noninteractive_tabindex, a11y_no_noninteractive_element_interactions, a11y_no_interactive_element_to_noninteractive_role -->
    <svg
      width={W}
      height={H}
      role="application"
      aria-label="Last {verdicts.length} verdicts, oldest first. Arrow keys move, Enter opens."
      tabindex="0"
      onpointermove={move}
      onpointerleave={() => (at = null)}
      onclick={() => v && onpick(v.node.key)}
      onkeydown={key}
      onblur={() => (at = null)}
    >
      {#each [0, 5, 10] as g}<line x1={L} x2={W} y1={y(g)} y2={y(g)} class="grid" /><text x="0" y={y(g) + 4}>{g}</text
        >{/each}
      {#if v}<line x1={x(at)} x2={x(at)} y1={T} y2={H - B} class="cross" />{/if}
      <path d={path} />
      {#each verdicts as d, i (d.node.key)}<circle
          cx={x(i)}
          cy={y(d.mark)}
          r={i === at || d.node.key === sel ? 5.5 : 4}
          class={{ open: !d.given }}
        />{/each}
    </svg>
  {:else}<p>Scores appear here once you judge some work.</p>{/if}
</div>
<div class="sr">
  <table>
    <caption>Verdicts, oldest first</caption><tbody
      >{#each verdicts as d (d.node.key)}<tr
          ><td>{d.node.date}</td><td>{d.node.title}</td><td>{d.mark}</td><td
            >{d.given ? "your score" : "read by the agent"}</td
          ></tr
        >{/each}</tbody
    >
  </table>
</div>

<style>
  .head {
    display: flex;
    gap: 14px;
    justify-content: space-between;
    font-size: 13px;
    color: var(--ink2);
    height: 20px;
    white-space: nowrap;
  }
  h2 {
    font-size: 13px;
    font-weight: 550;
  }
  ul {
    display: flex;
    gap: 12px;
  }
  li {
    display: flex;
    gap: 5px;
    align-items: center;
  }
  .dot,
  .line {
    flex: none;
  }
  .dot {
    width: 8px;
    height: 8px;
    border-radius: 50%;
    background: var(--verdict);
  }
  .dot.open {
    background: none;
    box-shadow: inset 0 0 0 1.8px var(--verdict);
  }
  .line {
    width: 13px;
    height: 2px;
    background: var(--ink);
  }
  .now {
    overflow: hidden;
    text-overflow: ellipsis;
  }
  .now b {
    color: var(--ink);
  }
  .plot {
    margin-top: auto;
  }
  svg {
    display: block;
    cursor: pointer;
    touch-action: pan-y;
  }
  .grid {
    stroke: var(--line);
  }
  .cross {
    stroke: var(--link);
  }
  text {
    fill: var(--ink2);
    font-size: 11px;
    font-variant-numeric: tabular-nums;
  }
  path {
    fill: none;
    stroke: var(--ink);
    stroke-width: 2;
    stroke-linejoin: round;
    stroke-linecap: round;
  }
  circle {
    fill: var(--verdict);
    stroke: var(--ground);
    stroke-width: 2;
    transition: r 0.12s;
  }
  circle.open {
    fill: var(--ground);
    stroke: var(--verdict);
    stroke-width: 1.8;
  }
  p {
    color: var(--ink2);
    font-size: 13px;
  }
  @media (max-width: 760px) {
    .head {
      height: auto;
      flex-wrap: wrap;
      white-space: normal;
    }
    ul {
      flex-wrap: wrap;
    }
  }
</style>
