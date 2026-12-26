<script>
  import Icon from "./Icon.svelte"
  import { newer, when } from "./memory.js"
  let { list, near, sel, onpick } = $props()
  let by = $state("date")
  let down = $state(true)
  const mark = (n) => n.score ?? n.felt
  const ties = (n) => near.get(n.key).filter((x) => x.real).length
  const text = (k) => (a, b) => (a[k] || "").localeCompare(b[k] || "")
  const COLS = [
    ["title", "Memory", text("title")],
    ["kind", "Kind", text("kind")],
    ["project", "Project", text("project")],
    ["part", "Part", text("part")],
    ["mark", "Score", (a, b) => mark(a) - mark(b)],
    ["ties", "Links", (a, b) => ties(a) - ties(b)],
    ["date", "Date", (a, b) => newer(b, a)],
  ]
  const NUMBERS = ["mark", "ties", "date"]
  const rows = $derived.by(() => {
    const f = COLS.find((c) => c[0] === by)[2]
    const none = (n) => (by === "mark" ? mark(n) == null : by === "part" && !n.part) // rows without a value stay at the end either way
    return [...list].sort((a, b) => none(a) - none(b) || (none(a) ? 0 : (down ? -1 : 1) * f(a, b)) || newer(a, b))
  })
  function order(k) {
    if (by === k) down = !down
    else {
      by = k
      down = NUMBERS.includes(k)
    }
  }
</script>

<div class="table">
  <table>
    <thead
      ><tr
        >{#each COLS as [k, name]}<th
            class={{ n: k === "mark" || k === "ties" }}
            aria-sort={by === k ? (down ? "descending" : "ascending") : "none"}
            ><button onclick={() => order(k)}>{name}<i>{by === k ? (down ? "↓" : "↑") : ""}</i></button></th
          >{/each}</tr
      ></thead
    >
    <tbody
      >{#each rows as n (n.key)}<tr class={{ sel: n.key === sel }} onclick={() => onpick(n.key)}>
          <td
            ><div class="title">
              <Icon node={n} /><button
                onclick={(e) => {
                  e.stopPropagation()
                  onpick(n.key)
                }}>{n.title}</button
              >
            </div></td
          >
          <td>{n.kind}</td><td>{n.project}</td><td>{n.part || ""}</td>
          <td class="n"
            >{#if n.score != null}<b>{n.score}</b>{:else if n.felt != null}<span
                title="Read by the agent from your reply">~{n.felt}</span
              >{/if}</td
          >
          <td class="n">{ties(n) || ""}</td><td class="date">{when(n)}</td></tr
        >{/each}</tbody
    >
  </table>
  <p>A score with ~ was read by the agent from your reply.</p>
</div>

<style>
  .table {
    position: absolute;
    inset: 0;
    overflow: auto;
    background: var(--ground);
  }
  table {
    border-collapse: collapse;
    width: 100%;
    font-size: 14px;
  }
  th {
    position: sticky;
    top: 0;
    z-index: 1;
    background: var(--ground);
    text-align: left;
    font-weight: 400;
    color: var(--ink2);
    font-size: 13px;
    box-shadow: inset 0 -1px var(--line);
  }
  th button {
    min-width: 44px;
    height: 44px;
    white-space: nowrap;
  }
  th button:hover,
  th:not([aria-sort="none"]) {
    color: var(--ink);
  }
  th i {
    display: inline-block;
    width: 14px;
    text-align: center;
    font-style: normal;
  }
  th,
  td {
    padding-inline: 10px;
  }
  th:first-child,
  td:first-child {
    padding-left: 24px;
  }
  td {
    padding-block: 11px;
    border-bottom: 1px solid var(--line);
    vertical-align: top;
    color: var(--ink2);
  }
  tbody tr {
    cursor: pointer;
  }
  tbody tr:hover,
  .sel {
    background: var(--raise);
  }
  .title {
    display: flex;
    gap: 9px;
    min-width: 230px;
  }
  .title :global(svg) {
    margin-top: 4px;
  }
  .title button {
    margin-block: -11px;
    padding-block: 11px;
    color: var(--ink);
    font-weight: 400;
  }
  .n {
    text-align: right;
    font-variant-numeric: tabular-nums;
  }
  .n b {
    color: var(--ink);
    font-weight: 400;
  }
  .date {
    white-space: nowrap;
    font-variant-numeric: tabular-nums;
  }
  p {
    padding: 14px 24px;
    font-size: 13px;
    color: var(--ink2);
  }
</style>
