// amoire's hard stop in OpenCode 2: asks gate.py before each shell command. The rules live in gate.py, not here.
// Installed as a link in ~/.config/opencode/plugins/. If gate.py is missing, commands go through:
// Python's own exit code for a missing file is 2, the code that refuses.
import { spawnSync } from "node:child_process"
import { existsSync, realpathSync } from "node:fs"
import { dirname, join } from "node:path"
import { fileURLToPath } from "node:url"

const GATE = join(dirname(realpathSync(fileURLToPath(import.meta.url))), "gate.py")  // beside this file, also through the link

export default {
  id: "amoire-gate",
  async setup(ctx: any) {
    await ctx.tool.hook("execute.before", (event: any) => {
      const command = event.input?.command
      if ((event.tool !== "shell" && event.tool !== "bash") || typeof command !== "string" || !existsSync(GATE)) return
      const cwd = event.input.workdir ?? event.input.cwd ?? ctx.location.directory
      const r = spawnSync("/usr/bin/python3", [GATE, "hook"], { input: JSON.stringify({ tool_input: { command }, cwd }), encoding: "utf8", timeout: 10000 })
      if (r.status === 2) throw new Error(r.stderr.trim())
    })
  },
}
