<script>
  import Trend from "./Trend.svelte"
  let { m, verdicts, sel, onpick } = $props()
</script>

<Trend {verdicts} {sel} {onpick} />
<dl>
  {#if m.givenN}<div>
      <dt>{m.given.toFixed(1)}</dt>
      <dd>average of the {m.givenN} scores you gave</dd>
    </div>{/if}
  {#if m.readN}<div>
      <dt>{m.read.toFixed(1)}</dt>
      <dd>average of {m.readN} read from your replies, when you gave no number</dd>
    </div>{/if}
</dl>

<style>
  dl {
    margin-top: 20px;
    border-top: 1px solid var(--line);
  }
  div {
    display: grid;
    grid-template-columns: 56px 1fr;
    align-items: baseline;
    padding-top: 14px;
  }
  dt {
    font-size: 24px;
    font-weight: 500;
    line-height: 1.2;
  }
  dd {
    color: var(--ink2);
  }
</style>
