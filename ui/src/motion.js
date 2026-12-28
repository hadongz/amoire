import { tick } from "svelte"

export const calm = matchMedia("(prefers-reduced-motion: reduce)").matches
let running = null

/** Makes a change and lets the browser move from the old picture to the new one; the styles are in app.css. It moves
 * pictures of the panels, so a long table is laid out once and not on every frame. Without support the change is just made.
 * how: next or before (another page), open, close or swap (what stands beside the list) */
export function change(how, update) {
  if (calm || document.hidden || !document.startViewTransition) return update()
  document.documentElement.dataset.move = how
  const move = document.startViewTransition(async () => {
    update()
    await tick() // the page is changed,
    await tick() // and has put the focus and the scroll position right
  })
  running = move
  move.ready.catch(() => {}) // a quick second click skips the motion of the first one, never its change
  move.finished.finally(() => {
    if (running !== move) return
    running = null
    delete document.documentElement.dataset.move
  })
}

/** While pictures move, the browser gives a click on them to what stands around them. Someone who clicks through a list is
 * faster than the motion: end it, and pass the click on to what stands there */
addEventListener("click", async (e) => {
  if (!running || !e.target.matches("html, body, #app, #app > div, main")) return
  const { clientX, clientY } = e
  running.skipTransition()
  await running?.finished
  document.elementFromPoint(clientX, clientY)?.closest("a, button, tr")?.click()
})
