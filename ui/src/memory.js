// What the page knows about the memory: plain functions on the nodes and links of /api/graph, so they can be tested without a browser

export const KINDS = { lesson: "Lessons", verdict: "Verdicts", fact: "Facts" }
const pad = x => String(x).padStart(2, "0")
export const day = d => `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`
export const newer = (a, b) => (b.date || "").localeCompare(a.date || "") || (b.at || "").localeCompare(a.at || "") || b.key.localeCompare(a.key, undefined, { numeric: true })

/** Day and local time; only the day when no time was kept or it is about an earlier day. Same rule as records.when */
export function when(n) {
  if (!n.at) return n.date
  const d = new Date(n.at)
  return day(d) === n.date ? `${n.date} ${pad(d.getHours())}:${pad(d.getMinutes())}` : n.date
}

export function ago(n, now = new Date()) {
  if (n.at && day(new Date(n.at)) === n.date) {
    const m = Math.floor((now - new Date(n.at)) / 60000)
    if (m < 1) return "just now"
    if (m < 60) return `${m} min ago`
    if (m < 720) return `${Math.floor(m / 60)} h ago`
  }
  const days = Math.round((new Date(day(now)) - new Date(n.date)) / 864e5)
  return days <= 0 ? "today" : days === 1 ? "yesterday" : days < 7 ? `${days} days ago` : n.date
}

const mean = xs => xs.length ? xs.reduce((a, b) => a + b, 0) / xs.length : null

/** The numbers on top. A score the user gave and one an agent read from a reply are never mixed into one average. */
export function metrics(nodes, links, now = new Date()) {
  const recs = nodes.filter(n => n.group !== "hub"), have = new Set(recs.map(n => n.key))
  const back = i => day(new Date(now.getFullYear(), now.getMonth(), now.getDate() - i))
  const last = Array.from({ length: 14 }, (_, i) => back(13 - i)), per = Object.fromEntries(last.map(d => [d, 0]))
  for (const n of recs) if (n.date in per) per[n.date]++
  const lessons = recs.filter(n => n.group === "lesson"), used = {}
  let helped = 0, misled = 0
  for (const [, rel, to] of links) if (have.has(to) && (rel === "HELPED_BY" || rel === "MISLED_BY")) { used[to] = true; rel === "HELPED_BY" ? helped++ : misled++ }
  const given = recs.filter(n => n.score != null).map(n => n.score), read = recs.filter(n => n.score == null && n.felt != null).map(n => n.felt)
  return {
    total: recs.length, week: last.slice(7).reduce((s, d) => s + per[d], 0), days: last.map(d => ({ day: d, n: per[d] })),
    given: mean(given), givenN: given.length, read: mean(read), readN: read.length,
    helped, misled, lessons: lessons.length, waiting: lessons.filter(n => !used[n.key]).length, core: recs.filter(n => n.core).length,
  }
}

/** What following each lesson led to, best first; those without a result yet apart. Same trust as worth.trust: one result moves a lesson only a little */
export function ranking(nodes, links) {
  const n = new Map(nodes.filter(x => x.group !== "hub").map(node => [node.key, { node, helped: 0, misled: 0 }]))
  for (const [, rel, to] of links) { const x = n.get(to); if (x && rel === "HELPED_BY") x.helped++; if (x && rel === "MISLED_BY") x.misled++ }
  const all = [...n.values()].map(x => ({ ...x, uses: x.helped + x.misled, trust: 1 + .5 * (x.helped - x.misled) / (x.helped + x.misled + 2) }))
  return { ranked: all.filter(x => x.uses).sort((a, b) => b.trust - a.trust || b.uses - a.uses || newer(a.node, b.node)), waiting: all.filter(x => !x.uses && x.node.group === "lesson").map(x => x.node).sort(newer) }
}

/** Marked verdicts, oldest first, each with the average of itself and up to 4 before it (same project order as saved) */
export function trend(nodes, most = 40) {
  const all = nodes.filter(n => n.kind === "verdict" && (n.score ?? n.felt) != null).sort((a, b) => newer(b, a)).map(n => ({ node: n, mark: n.score ?? n.felt, given: n.score != null }))
  return all.map((v, i) => ({ ...v, avg: i < 2 ? null : mean(all.slice(Math.max(0, i - 4), i + 1).map(x => x.mark)) })).slice(-most)
}

/** Asks every second; as long as nothing was saved, the answer is an empty 304 */
export function watch(onGraph, onState) {
  let etag = "", raw = "", timer, stopped = false
  async function poll() {
    let wait = 1000
    try {
      const r = await fetch("/api/graph", { headers: etag ? { "If-None-Match": etag } : {} })
      if (r.status !== 304) {
        const text = await r.text(), g = JSON.parse(text)
        if (!r.ok) throw new Error(g.error)
        if (text !== raw) { onGraph(g, !raw); raw = text }
        etag = r.headers.get("ETag") || ""
      }
      onState("live")
    } catch (e) { onState("off", raw ? "" : String(e.message || e)); wait = 3000 }
    if (!stopped) timer = setTimeout(poll, wait)
  }
  poll()
  return () => { stopped = true; clearTimeout(timer) }
}
