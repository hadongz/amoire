<script>
  import { Tween } from "svelte/motion"
  import { cubicOut } from "svelte/easing"
  import Trend from "./Trend.svelte"
  let { m, asked, verdicts, sel, onpick } = $props()
  const quick = matchMedia("(prefers-reduced-motion: reduce)").matches ? 0 : 600
  const total = new Tween(0, { duration: quick, easing: cubicOut })
  $effect(() => {
    total.set(m.total)
  })
  const top = $derived(Math.max(1, ...m.days.map((d) => d.n)))
  const uses = $derived(m.helped + m.misled)
  const one = (x) => (x == null ? "–" : x.toFixed(1))
  const nice = (d) => new Date(d + "T12:00").toLocaleDateString(undefined, { month: "short", day: "numeric" })
</script>

<section aria-label="Metrics">
  <div class="tile">
    <h2>Memories</h2>
    <div class="row">
      <strong>{Math.round(total.current).toLocaleString()}</strong>
      <div class="bars" role="img" aria-label="New memories per day, last 14 days: {m.days.map((d) => d.n).join(', ')}">
        {#each m.days as d, i (d.day)}<i class={{ now: i > 6 }} title="{nice(d.day)}: {d.n} new"
            ><b style="height:{d.n ? Math.max(8, (d.n / top) * 100) : 0}%"></b></i
          >{/each}
      </div>
    </div>
    <p>{m.week} new in the last 7 days</p>
  </div>
  <div class="tile">
    <h2>Your scores</h2>
    <div class="row">
      <strong>{one(m.given)}</strong>{#if m.given != null}<span class="of">of 10</span>{/if}
    </div>
    <p>
      {m.givenN ? `from ${m.givenN} you gave` : "You gave none yet"}{m.readN
        ? `. Agents read ${one(m.read)} from ${m.readN} replies`
        : ""}
    </p>
  </div>
  <div class="tile">
    <h2>Lessons that helped</h2>
    <div class="row">
      <strong>{uses ? m.helped : "–"}</strong>{#if uses}<span class="of">of {uses} uses</span>{/if}
    </div>
    {#if uses}<div class="meter" role="img" aria-label="{m.helped} helped, {m.misled} misled">
        <i style="width:{(m.helped / uses) * 100}%"></i>
      </div>{/if}
    <p>{uses ? `${m.misled} misled. ` : ""}{m.waiting} of {m.lessons} lessons have no result yet</p>
  </div>
  <div class="tile">
    <h2>Sessions that asked</h2>
    <div class="row">
      <strong>{asked.sessions ? asked.asked : "–"}</strong>{#if asked.sessions}<span class="of"
          >of {asked.sessions}</span
        >{/if}
    </div>
    <p>{asked.sessions ? "Before a costly step" : "Counts from the next session on"}</p>
  </div>
  <div class="tile wide"><Trend {verdicts} {sel} {onpick} /></div>
</section>

<style>
  section {
    display: grid;
    grid-template-columns: 1.25fr 1.15fr 1.25fr 0.8fr 2.2fr;
    border-block: 1px solid var(--line);
  }
  .tile {
    padding: 16px 20px 15px;
    border-left: 1px solid var(--line);
    display: flex;
    flex-direction: column;
  }
  .tile:first-child {
    border-left: 0;
  }
  h2 {
    font-size: 13px;
    font-weight: 550;
    color: var(--ink2);
  }
  .row {
    display: flex;
    align-items: flex-end;
    gap: 8px;
    margin: 2px 0 6px;
  }
  strong {
    font-size: 38px;
    font-weight: 620;
    line-height: 1.1;
    letter-spacing: -0.025em;
  }
  .of {
    color: var(--ink2);
    padding-bottom: 5px;
  }
  p {
    margin-top: auto;
    font-size: 13px;
    line-height: 1.4;
    color: var(--ink2);
  }
  .bars {
    flex: 1;
    max-width: 150px;
    margin-left: auto;
    height: 38px;
    display: flex;
    gap: 2px;
    align-items: stretch;
  }
  .bars i {
    flex: 1;
    display: flex;
    align-items: flex-end;
  }
  .bars b {
    width: 100%;
    border-radius: 2px 2px 0 0;
    background: var(--link);
    transition: height 0.5s;
  }
  .bars .now b {
    background: var(--ink);
  }
  .meter {
    height: 6px;
    border-radius: 3px;
    background: color-mix(in srgb, var(--lesson) 24%, var(--ground));
    margin-bottom: 7px;
    overflow: hidden;
  }
  .meter i {
    display: block;
    height: 100%;
    border-radius: 3px;
    background: var(--lesson);
    transition: width 0.5s;
  }
  @media (max-width: 1180px) {
    section {
      grid-template-columns: repeat(4, 1fr);
    }
    .wide {
      grid-column: 1/-1;
      border-left: 0;
      border-top: 1px solid var(--line);
    }
  }
  @media (max-width: 760px) {
    section {
      grid-template-columns: 1fr 1fr;
    }
    .tile:nth-child(3) {
      border-left: 0;
    }
    .tile:nth-child(n + 3) {
      border-top: 1px solid var(--line);
    }
    .tile {
      padding: 14px 16px;
    }
    .bars {
      display: none;
    }
  }
</style>
