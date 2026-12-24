# amoire

A memory for AI coding agents. What you said about their work, the lessons from it and the facts that stay true are kept in one graph on your own computer, shared by Claude Code and OpenCode, separate for each project.

- **recall**: before a job, the agent gets the few lessons that fit, with what happened when they were learned.
- **remember**: the agent saves your verdict in your exact words, a fact, or a lesson, and links them to each other.
- **Results count**: a lesson that helped moves up, one that misled moves down, for every model alike, whoever wrote it.
- **Core memories**: the few moments you choose to keep in view for every job.
- **A map** of everything it knows, in your browser.
- **Local:** no account, no API key. amoire sends nothing anywhere; what `recall` returns goes to the model of the app you use.

Runs on macOS and Linux (tested on macOS only), not on Windows.

## Install
Needs Python 3.9 or newer.
```sh
cd amoire
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

**Claude Code**, for all projects:
```sh
claude mcp add amoire -s user -- python3 "$PWD/server.py"
```

**OpenCode**, in `~/.config/opencode/opencode.json`:
```json
"mcp": {
  "servers": {
    "amoire": {
      "type": "local",
      "command": ["python3", "/full/path/to/amoire/server.py", "--client", "opencode"]
    }
  }
}
```
Add `"--hide-said"` to the command if `recall` should leave out your literal words, for example because the model there is another company's.

Open a new session afterwards. Moving the folder means changing these paths.

## Use
Just work. The agent is told to call `recall` before a job you will judge, and `remember` when you judge it. You can also say "remember that ..." or "what do you know about ...".

| | |
|---|---|
| `python3 app.py` | the map, at http://127.0.0.1:4747 |
| `python3 memory.py --help` | everything else: search, general ideas, rules, sealed guesses, tidying up |
| `python3 memory.py ask "MATCH (l:Lesson)-[:PROVEN_BY]->(v:Verdict) RETURN l.title, count(v) AS n ORDER BY n DESC"` | your own question to the graph, in Cypher, read only |

A project is recognised by the name of its git repository. Two repositories with the same name share a memory.

## How it works
- The memory is a graph in [Relate](https://pypi.org/project/relate-db/), in `data/graph`. No server: each save or lookup opens it for a moment. Many can read at once, writers wait for each other.
- `recall` finds what happened before with full-text search, then follows the links to the lessons it taught, because a lesson rarely uses the words of the job.
- You gave no score? The agent reads your reply and saves its own reading, marked as such, never as your number.
- How strong a moment was = how good or bad it was × how unexpected. It only decides what gets attention: strong ones are suggested to you as a core memory (`memory.py core`), at most 5 per project. Whether a lesson is trusted depends on its results.
- How you tend to react to work is kept for all projects, once two verdicts show it or you said it.
- Projects stay apart, except for lessons marked general. Whoever saves a lesson must decide: say it without the project's words, with *when* it applies, or give the reason it stays. Other projects see only that general text, at most 2 per `recall`, and only when at least two words of the job match. A verdict anywhere can mark them as helped or misled. On the map, dashed lines join them to one mark, "General lessons": available everywhere, not used everywhere.
- A fact or lesson may rest on a verdict from another project, written `project:id`. The map draws that link; `recall` in the other project does not follow it.
- A save counts only after it is read back the same. Your verdicts can't be altered or removed by a save.
- After each save a plain copy is written to `data/projects`, and one a day is kept in `data/backup`. If the graph ever breaks: `python3 memory.py rebuild`.
- **`data/` is your memory.** Git ignores it. Back it up yourself, and don't share it.

## Settings, all optional
`data/settings.json`, by project name:
```json
{
  "my-project": {
    "copy": "~/code/my-project/memory.jsonl",
    "areas": ["design", "code", "all"],
    "part": "page"
  }
}
```
`copy`: one more copy after every save, so that project's git backs it up. `areas`: the only areas allowed. `part`: what a piece of work is called there; it also becomes an option of the command (`--page`).

## Optional: a stop for Remotion videos
`gate.py` refuses to render a whole video before you have approved a short motion test. `python3 gate.py --help` explains it.
- Claude Code: a `PreToolUse` hook for `Bash` that runs `python3 /full/path/to/amoire/gate.py hook`. If that file is missing, Python's error blocks every command, so remove the hook before you move or delete the folder.
- OpenCode: `ln -s "$PWD/opencode-plugin.ts" ~/.config/opencode/plugins/amoire-gate.ts`

## Tests
`.venv/bin/python -m unittest tests.test_server tests.test_gate` (the second needs ffmpeg)
