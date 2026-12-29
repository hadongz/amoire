<script>
  import Icon from "./Icon.svelte"
  import Item from "./Item.svelte"
  import { newer, when } from "./memory.js"
  let { node, near, by, onpick, onmap = null } = $props()
  const WENT = { right: "went right", wrong: "went wrong" }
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
    for (const x of near.get(node.key) || []) {
      if (!x.real) continue
      const t = (WORDS[x.rel] || [x.rel.toLowerCase().replaceAll("_", " "), "Linked from"])[x.back]
      m.has(t) || m.set(t, [])
      m.get(t).push(x.node)
    }
    const ignored = (node.ignored || []).map((k) => by.get(k)).filter(Boolean)
    if (ignored.length) m.set("Fitted, but not followed in", ignored)
    return [...m].map(([t, ns]) => [t, ns.sort(newer)])
  })
  const parts = $derived(
    [
      ["Short version, for the start of a chat", node.short],
      ["Why it ended so", node.gist],
      ["What was chosen in the end", node.chose],
      ["Lesson", node.lesson],
      ["Question to ask", node.ask],
      ["Check of the finished work", node.check],
      ["Your score", node.score],
      ["A score that is not in your words, so it counts for nothing", node.unsaid],
      [
        "No score given, read from your reply as",
        node.felt != null ? `${node.felt} of 10: ${node.felt_why || ""}` : null,
      ],
      ["For other projects", node.general ? `${node.general} Holds when: ${node.when}` : null],
      ["Stays in this project", node.only_here],
      ["Status", node.status],
    ].filter((p) => p[1] != null && p[1] !== ""),
  )
</script>

<div class="mt-2 flex items-center gap-1.75 text-xs text-ink2">
  <Icon {node} />{node.kind}{WENT[node.went] ? ` that ${WENT[node.went]}` : ""}, {node.project}{node.part
    ? `, ${node.part}`
    : ""}
</div>
<h2 class="mt-2 mb-1.5 text-[23px] leading-tight font-medium">{node.title}</h2>
<p class="mb-4 flex items-center justify-between gap-1.75 text-xs text-ink2">{when(node)} <span>{node.id}</span></p>
{#if node.said}<blockquote
    class="mb-4.5 font-words text-[21px] leading-[1.36] whitespace-pre-line before:content-['“'] after:content-['”']"
  >
    {node.said}
  </blockquote>{/if}
{#if node.what && node.what !== node.title}<p>{node.what}</p>{/if}
{#each parts as [t, x]}<h3 class="mt-5 mb-1 text-xs text-ink2">{t}</h3>
  <p>{x}</p>{/each}
{#each sets as [t, ns]}<h3 class="mt-5 mb-1 text-xs text-ink2">{t}</h3>
  <ul>
    {#each ns as n (n.key)}<li><Item node={n} {onpick} /></li>{/each}
  </ul>{/each}
{#if onmap}<button class="mt-6 min-h-11 border border-line px-4 hover:bg-raise" onclick={() => onmap(node.key)}>
    Show on the map
  </button>{/if}
