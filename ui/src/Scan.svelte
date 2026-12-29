<script>
  import { onMount } from "svelte"
  import Item from "./Item.svelte"
  let { found = $bindable(), project, by, onpick } = $props()
  onMount(scan)
  const BUTTON = "min-h-11 border border-line px-4 hover:bg-raise disabled:opacity-50"
  const HINT = "pt-3.5 text-sm text-ink2"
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

<button class={[BUTTON, "mt-3"]} disabled={busy} onclick={scan}>{busy ? "Scanning" : "Scan again"}</button>
{#if trouble}<p class={HINT} role="alert">That did not work: {trouble}</p>{/if}
{#if found}<div class="grid grid-cols-2 gap-x-14 @max-md:grid-cols-1">
    <section>
      <h2 class="mt-7 text-lg font-medium">Open choices ({choices.length})</h2>
      <p class={HINT}>
        A choice closes by itself after a day without a verdict, so nothing here has to be done. If one of these
        verdicts judged it, link it: the next in time stands first, but it is not always the right one.
      </p>
      {#if choices.length > 1}<button
          class={[BUTTON, "mt-3"]}
          disabled={busy}
          onclick={() => (sure ? closeAll() : (sure = true))}
          onblur={() => (sure = false)}
        >
          {sure ? `Yes, close all ${choices.length}. There is no undo` : `Close all ${choices.length}`}
        </button>{/if}
      {#each choices as c (c.project + c.id)}
        <div class="mt-5 border-t border-line pt-4">
          <small class="text-xs text-ink2">{c.project}, {c.id}</small>
          <p>{c.choosing}</p>
          <ul>
            {#each records(c.verdicts) as n (n.key)}<li class="flex items-center gap-4">
                <div class="flex-1 pl-3"><Item node={n} {onpick} /></div>
                <button
                  class={BUTTON}
                  disabled={busy}
                  onclick={() => link(c, n.key.slice(n.key.indexOf(":") + 1))}
                  aria-label="Link {c.id} to {n.title}"
                >
                  Link
                </button>
              </li>{:else}<li class="flex items-center gap-4">
                <small class="text-xs text-ink2">No later verdict yet.</small>
              </li>{/each}
          </ul>
          <button
            class={BUTTON}
            disabled={busy}
            onclick={() => link(c, "none")}
            aria-label="Close {c.id} without a verdict"
          >
            Close without a verdict
          </button>
        </div>
      {:else}<p class={HINT}>None: every choice was judged or closed.</p>{/each}
    </section>
    <section>
      <h2 class="mt-7 text-lg font-medium">
        Records to look at ({groups.reduce((sum, [, faults]) => sum + faults.length, 0)})
      </h2>
      {#each groups as [[name, todo], faults] (name)}
        <details open>
          <summary class="flex min-h-11 cursor-pointer items-center gap-2">{name} <b>{faults.length}</b></summary>
          <p class={HINT}>{todo}</p>
          {#each faults as f (f.id + f.note)}
            <div class="border-t border-line py-2">
              {#if f.note}<small class="text-xs text-ink2">{f.project}: {f.note}</small>{/if}
              {#each records(f.keys) as n (n.key)}<Item node={n} {onpick} />{/each}
              {#if f.kind !== "broken"}<button class={BUTTON} disabled={busy} onclick={() => keep(f)}>
                  Keep as is
                </button>{/if}
            </div>
          {/each}
        </details>
      {:else}<p class={HINT}>Nothing found.</p>{/each}
    </section>
  </div>{/if}
