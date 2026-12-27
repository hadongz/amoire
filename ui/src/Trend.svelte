<script>
  import { tone } from "./memory.js"
  let { verdicts, sel, onpick } = $props()
  let W = $state(0)
  let at = $state(null)
  const H = 150
  const MIDDLE = H / 2 // a mark of 5
  const L = 24
  const R = 2
  const step = $derived((W - L - R) / Math.max(1, verdicts.length))
  const wide = $derived(Math.max(2, Math.min(14, step - 3)))
  const x = (i) => L + step * (i + 0.5)
  const y = (mark) => MIDDLE - ((mark - 5) / 5) * (MIDDLE - 2)
  const bar = (d) => ({ y: Math.min(y(d.mark), MIDDLE - 1), height: Math.max(2, Math.abs(y(d.mark) - MIDDLE)) })
  const average = $derived(verdicts.at(-1)?.avg)
  const v = $derived(at == null ? null : verdicts[at])
  function move(e) {
    const r = e.currentTarget.getBoundingClientRect()
    at = Math.max(0, Math.min(verdicts.length - 1, Math.floor((e.clientX - r.left - L) / step)))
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

<div class="trend">
  <div class="head">
    <div class="base" aria-hidden={v ? "true" : undefined}>
      <h3>{verdicts.length ? `Your last ${verdicts.length} verdicts` : "No scores yet"}</h3>
      {#if average != null}<span>last five: {average.toFixed(1)}</span>{/if}
    </div>
    {#if v}<span class="now"><b>{v.mark}</b> {v.given ? "your score" : "read from your reply"}: {v.node.title}</span>{/if}
  </div>
  <div bind:clientWidth={W}>
    {#if verdicts.length}
      {#if W}
        <!-- svelte-ignore a11y_no_noninteractive_tabindex, a11y_no_noninteractive_element_interactions, a11y_no_interactive_element_to_noninteractive_role -->
        <svg
          viewBox="0 0 {W} {H}"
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
          <text x="0" y="11">10</text><text x="0" y={MIDDLE + 4}>5</text><text x="0" y={H - 2}>0</text>
          <line x1={L} x2={W} y1={MIDDLE} y2={MIDDLE} />
          {#each verdicts as d, i (d.node.key)}<rect
              x={x(i) - wide / 2}
              width={wide}
              {...bar(d)}
              style="--tone:var(--{tone(d.node)})"
              class={{ read: !d.given, dim: at != null && i !== at, sel: d.node.key === sel }}
            />{/each}
        </svg>
      {/if}
      <p>
        Up is above 5. Solid: you gave the number, outlined: read from your reply. Red went wrong, white went right,
        grey was in between.
      </p>
    {:else}<p>Scores appear here once you judge some work.</p>{/if}
  </div>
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
  .trend {
    display: flex;
    flex-direction: column;
    gap: 10px;
    padding-top: 16px;
  }
  .head {
    position: relative;
    font-size: 14px;
    color: var(--ink2);
    white-space: nowrap;
  }
  .base {
    display: flex;
    justify-content: space-between;
    gap: 14px;
  }
  h3 {
    font-size: 14px;
    font-weight: 500;
    color: var(--ink);
  }
  .now {
    position: absolute;
    inset: 0;
    overflow: hidden;
    text-overflow: ellipsis;
    background: var(--ground);
  }
  .now b {
    color: var(--ink);
  }
  svg {
    display: block;
    width: 100%;
    cursor: pointer;
    touch-action: pan-y;
  }
  line {
    stroke: var(--field);
  }
  text {
    fill: var(--ink2);
    font-size: 13px;
    font-variant-numeric: tabular-nums;
  }
  rect {
    fill: var(--tone);
    stroke: var(--tone);
    stroke-width: 1.5;
  }
  .read {
    fill: var(--ground);
  }
  .dim {
    opacity: 0.35;
  }
  .sel {
    opacity: 1;
    stroke-width: 3;
  }
  p {
    margin-top: 5px;
    color: var(--ink2);
    font-size: 13px;
  }
</style>
