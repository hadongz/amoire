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

export const mean = (xs) => (xs.length ? xs.reduce((a, b) => a + b, 0) / xs.length : null)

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

/** Where a choice stands: what the user called it, or else what it still waits for */
export const STATES = {
  judge: "Not judged",
  good: "Good",
  bad: "Bad",
  open: "No verdict yet",
  closed: "Closed",
}
function stateOf(c) {
  return c.was || (c.verdict ? "judge" : c.closed ? "closed" : "open")
}

/** What became of a lesson, the worst first: it led work wrong, nobody followed it although it fitted, it helped, or nothing yet */
export const RESULTS = { misled: "Misled", ignored: "Not followed", helped: "Helped", none: "No result yet" }
export function results(n) {
  const found = Object.keys(RESULTS).filter((k) => (k === "ignored" ? n.ignored?.length : n[k]))
  return found.length ? found : ["none"]
}

export const mark = (n) => n?.score ?? n?.felt

/** The verdicts by piece of work, each with its rounds from the first to the last; the piece judged last comes first */
export function pieces(nodes) {
  const found = new Map()
  for (const n of nodes.filter((n) => n.kind === "verdict").sort((a, b) => newer(b, a))) {
    const part = n.part?.replace(/\s+v\d+(\s*[/,-]\s*v?\d+)*$/i, "") // agents number the rounds of one job: "poster v2", "poster v4/v5"
    const key = part ? `${n.project}/${part}` : n.key
    if (!found.has(key)) found.set(key, { key, title: part || n.title, project: n.project, rounds: [] })
    found.get(key).rounds.push(n)
  }
  return [...found.values()].map((p) => ({ ...p, last: p.rounds.at(-1) })).sort((a, b) => newer(a.last, b.last))
}

/** How many memories were saved on each of the last days, today last */
export function perDay(nodes, now = new Date(), days = 30) {
  const count = new Map()
  for (const n of nodes) if (n.group !== "hub") count.set(n.date, (count.get(n.date) || 0) + 1)
  return Array.from({ length: days }, (_, i) => {
    const d = day(new Date(now.getFullYear(), now.getMonth(), now.getDate() - (days - 1 - i)))
    return { day: d, n: count.get(d) || 0 }
  })
}

/** Did agents ask before a costly step, in this project or all, and what came of it. nodes: Map by key; words: what is searched for */
export function choices(g, project = "", nodes = new Map(), words = []) {
  const mine = (x) => !project || x.project === project
  const sessions = (g.sessions || []).filter(mine)
  const all = (g.choices || [])
    .filter(mine)
    .map((c) => ({ ...c, cases: c.shown.map((k) => nodes.get(k)).filter(Boolean), end: nodes.get(c.verdict) }))
    .map((c) => ({ ...c, state: stateOf(c) }))
  const list = all.filter((c) => {
    const t = [c.id, c.choosing, c.instead, c.why, c.end?.chose].join(" ").toLowerCase()
    return words.every((w) => t.includes(w))
  })
  const told = all.filter((c) => c.took)
  return {
    all,
    list,
    told: told.length,
    planned: told.filter((c) => c.took === "as planned").length,
    sessions: sessions.length,
    recalled: sessions.filter((s) => s.recall).length,
    asked: sessions.filter((s) => s.asked).length,
    good: all.filter((c) => c.was === "good").length, // only what the user said; the work's mark is no judgement of the choice
    bad: all.filter((c) => c.was === "bad").length,
  }
}

/** Where a complaint stands. An agent can only claim that it is fixed: that one is still open */
export const STANDS = {
  open: "Open",
  look: "You have to look",
  claimed: "Claimed fixed",
  checked: "Checked",
  closed: "Closed",
}

/** What an agent said of its fix: whether its check had seen the fault in the version you turned down. Older claims don't say */
export const claimKind = (claim) => (claim.checked == null ? "claimed" : claim.checked ? "checked" : "look")

/** What the user wanted changed, in this project or all. last: how they said it the last time */
export function complaints(g, project = "", words = []) {
  const all = (g.complaints || [])
    .filter((c) => !project || c.project === project)
    .map((c) => ({
      ...c,
      last: c.said.at(-1),
      times: c.said.length,
      state: c.closed ? "closed" : c.claim ? claimKind(c.claim) : "open",
    }))
  const list = all.filter((c) => {
    const t = [c.id, ...c.said.flatMap((x) => [x.words, x.part])].join(" ").toLowerCase()
    return words.every((w) => t.includes(w))
  })
  return { all, list, left: all.filter((c) => !c.closed).length }
}

/** The mark of a verdict in words: the user's number, or with ~ what an agent read from their reply */
export function marked(n) {
  if (n.score != null) return `${n.score} of 10`
  if (n.unsaid != null) return `${n.unsaid} of 10, but not your words`
  return n.felt != null ? `~${n.felt} of 10` : "no mark"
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
