<script>
  let { found = $bindable(), project, by, past, item } = $props()
  let busy = $state(false)
  let trouble = $state("")
  let sure = $state(false) // "Close all" asks once more
  // a group's name, and what to do about it: the page only links or closes choices and hides what you keep, the rest is for you and your agent
  const KINDS = {
    broken: ["Broken or changed", "python3 src/amoire/memory.py check tells more."],
    misled: ["Led work wrong", "Tell an agent whether to retire, reword or keep it."],
    skipped: ["Skipped, and the work failed", "The lesson stands first until it is followed."],
    alike: ["Look alike", "Merge only if both tell of the same incident."],
    empty: ["Missing fields", "The repair command has an agent fill them in."],
    untaught: ["Went wrong, no lesson saved", "Ask an agent what the lesson is, if there is one."],
  }
  const mine = (x) => !project || x.project === project
  const choices = $derived(found ? found.choices.filter(mine) : [])
  const groups = $derived(
    Object.entries(KINDS)
      .map(([kind, words]) => [words, found ? found.faults.filter((f) => f.kind === kind && mine(f)) : []])
      .filter(([, faults]) => faults.length),
  )
  const records = (keys) => keys.map((k) => by.get(k)).filter(Boolean)

  async function ask(path, options) {
    busy = true
    trouble = ""
    try {
      const reply = await fetch(path, options)
      const data = await reply.json()
      if (!reply.ok) throw new Error(data.error)
      return data
    } catch (e) {
      trouble = String(e.message || e)
    } finally {
      busy = false
    }
  }
  async function scan() {
    const data = await ask("/api/scan")
    if (data) found = data
  }
  const send = (path, body) =>
    ask(path, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) })
  const post = (choice, verdict) => send("/api/link", { project: choice.project, choice: choice.id, verdict })
  async function keep(fault) {
    if (await send("/api/keep", { finding: fault.id })) await scan()
  }
  async function link(choice, verdict) {
    if (await post(choice, verdict)) await scan()
  }
  async function closeAll() {
    sure = false
    for (const c of choices) if (!(await post(c, "none"))) return
    await scan()
  }
</script>

<p class="hint">Looks for choices that no verdict judged, and for records with something wrong.</p>
<button class="run" disabled={busy} onclick={scan}>{found ? "Scan again" : "Scan now"}</button>
{#if trouble}<p class="hint" role="alert">That did not work: {trouble}</p>{/if}
{#if found}
  <h2>Open choices ({choices.length})</h2>
  <p class="hint">
    Link the verdict that judged a choice, the next in time first. If none did, close it: it leaves this list and the
    agents' open list, and stays in Choices.
  </p>
  {#if choices.length > 1}<button
      class="run"
      disabled={busy}
      onclick={() => (sure ? closeAll() : (sure = true))}
      onblur={() => (sure = false)}
      >{sure ? `Yes, close all ${choices.length}. There is no undo` : `Close all ${choices.length}`}</button
    >{/if}
  {#each choices as c (c.project + c.id)}
    <div class="choice">
      <small>{c.project}, {c.id}</small>
      <p>{c.choosing}</p>
      <ul>
        {#each records(c.verdicts) as n (n.key)}<li>
            <div class="offer">{@render past(n)}</div>
            <button class="link" disabled={busy} onclick={() => link(c, n.key.slice(n.key.indexOf(":") + 1))} aria-label="Link {c.id} to {n.title}">
              Link
            </button>
          </li>{:else}<li><small>No later verdict yet.</small></li>{/each}
      </ul>
      <button class="link" disabled={busy} onclick={() => link(c, "none")} aria-label="Close {c.id} without a verdict"
        >Close without a verdict</button
      >
    </div>
  {/each}
  <h2>Records to look at ({groups.reduce((sum, [, faults]) => sum + faults.length, 0)})</h2>
  {#each groups as [[name, todo], faults] (name)}
    <details>
      <summary>{name} <b>{faults.length}</b></summary>
      <p class="hint">{todo}</p>
      {#each faults as f (f.id + f.note)}
        <div class="fault">
          {#if f.note}<small>{f.project}: {f.note}</small>{/if}
          {#each records(f.keys) as n (n.key)}{@render item(n)}{/each}
          {#if f.kind !== "broken"}<button class="link" disabled={busy} onclick={() => keep(f)}>Keep as is</button>{/if}
        </div>
      {/each}
    </details>
  {:else}<p class="hint">Nothing found.</p>{/each}
{/if}

<style>
  .hint {
    padding-top: 14px;
    color: var(--ink2);
    font-size: 14px;
  }
  .run,
  .link {
    min-height: 44px;
    border: 1px solid var(--line);
    padding: 0 16px;
  }
  .run {
    margin-top: 12px;
  }
  .run:hover,
  .link:hover {
    background: var(--raise);
  }
  button:disabled {
    opacity: 0.5;
  }
  h2 {
    margin-top: 28px;
    font-size: 17px;
    font-weight: 500;
  }
  .choice {
    margin-top: 20px;
    padding-top: 16px;
    border-top: 1px solid var(--line);
  }
  small {
    color: var(--ink2);
    font-size: 13px;
  }
  li {
    display: flex;
    gap: 16px;
    align-items: center;
  }
  .offer {
    flex: 1;
    min-width: 0;
    padding-left: 12px;
  }
  summary {
    min-height: 44px;
    display: flex;
    align-items: center;
    gap: 8px;
    cursor: pointer;
  }
  .fault {
    padding: 8px 0;
    border-top: 1px solid var(--line);
  }
</style>
