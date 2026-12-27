// What the page knows about the memory: plain functions on the nodes and links of /api/graph, so they can be tested without a browser

export const KINDS = { lesson: "Lessons", verdict: "Verdicts", fact: "Facts" }
/** The name of the colour a memory is drawn in, see app.css */
export function tone(n) {
  if (n.group === "verdict" && n.went === "wrong") return "wrong"
  return n.group in KINDS ? n.group : "quiet"
}

/** Marks saved today glow */
export const isToday = (n, today) => n.date === today

const pad = (x) => String(x).padStart(2, "0")
export const day = (d) => `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`
export const newer = (a, b) =>
  (b.date || "").localeCompare(a.date || "") ||
  (b.at || "").localeCompare(a.at || "") ||
  b.key.localeCompare(a.key, undefined, { numeric: true })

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

const mean = (xs) => (xs.length ? xs.reduce((a, b) => a + b, 0) / xs.length : null)

/** For the name of each project on the map: how many memories it has, how many are found, how many verdicts went wrong */
export function perProject(nodes, hits) {
  const count = new Map()
  for (const n of nodes) {
    if (n.group === "hub") continue
    if (!count.has(n.project)) count.set(n.project, { all: 0, found: 0, wrong: 0 })
    const c = count.get(n.project)
    c.all++
    if (!hits || hits.has(n.key)) c.found++
    if (n.went === "wrong") c.wrong++
  }
  return count
}

/** The numbers of the memory. A score the user gave and one an agent read from a reply are never mixed into one average. */
export function metrics(nodes, now = new Date()) {
  const recs = nodes.filter((n) => n.group !== "hub")
  const sum = (k) => recs.reduce((s, n) => s + (n[k] || 0), 0)
  const back = (i) => day(new Date(now.getFullYear(), now.getMonth(), now.getDate() - i))
  const last = Array.from({ length: 14 }, (_, i) => back(13 - i))
  const per = Object.fromEntries(last.map((d) => [d, 0]))
  for (const n of recs) if (n.date in per) per[n.date]++
  const lessons = recs.filter((n) => n.group === "lesson")
  const given = recs.filter((n) => n.score != null).map((n) => n.score)
  const read = recs.filter((n) => n.score == null && n.felt != null).map((n) => n.felt)
  return {
    total: recs.length,
    week: last.slice(7).reduce((s, d) => s + per[d], 0),
    days: last.map((d) => ({ day: d, n: per[d] })),
    given: mean(given),
    givenN: given.length,
    read: mean(read),
    readN: read.length,
    helped: sum("helped"),
    misled: sum("misled"),
    lessons: lessons.length,
    waiting: lessons.filter((n) => !n.helped && !n.misled).length,
  }
}

/** What following each lesson led to, best first; those without a result yet apart. Only for the user to see, recall doesn't go by it. The + 2: one result moves a lesson only a little */
export function ranking(nodes) {
  const all = nodes
    .filter((n) => n.group !== "hub")
    .map((node) => ({ node, helped: node.helped || 0, misled: node.misled || 0 }))
    .map((x) => ({
      ...x,
      uses: x.helped + x.misled,
      trust: 1 + (0.5 * (x.helped - x.misled)) / (x.helped + x.misled + 2),
    }))
  return {
    ranked: all.filter((x) => x.uses).sort((a, b) => b.trust - a.trust || b.uses - a.uses || newer(a.node, b.node)),
    waiting: all
      .filter((x) => !x.uses && x.node.group === "lesson")
      .map((x) => x.node)
      .sort(newer),
  }
}

/** Did agents ask before a costly step, in this project or all, and what came of it. nodes: Map by key; words: what is searched for */
export function choices(g, project = "", nodes = new Map(), words = []) {
  const mine = (x) => !project || x.project === project
  const sessions = (g.sessions || []).filter(mine)
  const list = (g.choices || [])
    .filter(mine)
    .map((c) => ({ ...c, cases: c.shown.map((k) => nodes.get(k)).filter(Boolean), end: nodes.get(c.verdict) }))
    .filter((c) => {
      const t = [c.choosing, c.instead, c.end?.chose].join(" ").toLowerCase()
      return words.every((w) => t.includes(w))
    })
  const ends = [...new Map(list.filter((c) => c.end).map((c) => [c.end.key, c.end])).values()] // one verdict can close several choices
  return {
    list,
    sessions: sessions.length,
    recalled: sessions.filter((s) => s.recall).length,
    asked: sessions.filter((s) => s.asked).length,
    hooks: Object.entries(g.hooks || {}).reduce((sum, [p, n]) => sum + (mine({ project: p }) ? n : 0), 0),
    right: ends.filter((n) => n.went === "right").length,
    wrong: ends.filter((n) => n.went === "wrong").length,
  }
}

/** Marked verdicts, oldest first, each with the average of itself and up to 4 before it (same project order as saved) */
export function trend(nodes, most = 40) {
  const all = nodes
    .filter((n) => n.kind === "verdict" && (n.score ?? n.felt) != null)
    .sort((a, b) => newer(b, a))
    .map((n) => ({ node: n, mark: n.score ?? n.felt, given: n.score != null }))
  return all
    .map((v, i) => ({ ...v, avg: i < 2 ? null : mean(all.slice(Math.max(0, i - 4), i + 1).map((x) => x.mark)) }))
    .slice(-most)
}

/** Asks every second; as long as nothing was saved, the answer is an empty 304 */
export function watch(onGraph, onState) {
  let etag = ""
  let raw = ""
  let timer
  let stopped = false
  async function poll() {
    let wait = 1000
    try {
      const r = await fetch("/api/graph", { headers: etag ? { "If-None-Match": etag } : {} })
      if (r.status !== 304) {
        const text = await r.text()
        const g = JSON.parse(text)
        if (!r.ok) throw new Error(g.error)
        if (text !== raw) {
          onGraph(g, !raw)
          raw = text
        }
        etag = r.headers.get("ETag") || ""
      }
      onState("live")
    } catch (e) {
      onState("off", raw ? "" : String(e.message || e))
      wait = 3000
    }
    if (!stopped) timer = setTimeout(poll, wait)
  }
  poll()
  return () => {
    stopped = true
    clearTimeout(timer)
  }
}
