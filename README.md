# amoire

A stand-alone memory and reasoning app for AI agents, for any kind of project. What you said about their work, the lessons from it and the facts that stay true are kept in one graph on your own computer, shared by every agent app you connect, separate for each project.

- **recall**: before a job, the agent gets the few lessons that fit, with what happened when they were learned, and a few general steps to think through before it acts.
- **guess**: before it shows you work, it must name the place in the work that shows each lesson was followed (a quote is looked up in the file), and the complaints you are most likely to have; it looks for each one and fixes what it finds. What it can't fix, it must tell you, and if you are likely to mind, it must first show you just that spot. Then it seals its guess: where that differs from your verdict, the memory lacks something.
- **feedback**: when you comment on the work, it gets the general ideas behind earlier feedback, each with a question to ask of the whole work, before it fixes anything.
- **remember**: it saves your verdict in your exact words, a fact, a lesson or an idea, and links them to each other.
- **Results count**: with each verdict the agent must say which of the lessons it was shown helped, misled, fitted but were not followed, or did not fit. The next agent sees the results beside the lesson, for every model alike, whoever wrote it. They don't move a lesson up or down; one that helped can also be found through that verdict, one that misled can't. Your verdict outranks the agent's word: a lesson the work went wrong on did not help, and if it was shown but not followed, the next agent is told.
- **Core memories**: the few moments that were strong, unexpected and taught something, and complaints you had to repeat. amoire picks them by itself and shows them at the jobs they fit; the ones you pick yourself are shown at every job.
- **A map** of everything it knows, in your browser.
- **Local:** no account, no API key. amoire sends nothing anywhere; what `recall` returns goes to the model of the app you use.

Works the same with any agent app that can start a local MCP server (stdio) and call its tools. It needs no shell, no skills or hooks of the app, and no particular model.

## Install
Needs Python 3.9 or newer.

**One command** (macOS/Linux): installs the package into `~/.amoire-app` and runs a setup wizard. The wizard finds Claude Code, OpenCode and GitHub Copilot CLI on your machine, asks whether to add amoire's MCP server to all of them, whether to make amoire their main memory by adding a Memory section to the apps' global instructions (backed up; OpenCode reads Claude Code's `CLAUDE.md` when it has no `AGENTS.md` of its own, so then the section goes there, for both), whether to turn Claude Code's own auto memory off (uninstall turns it back on automatically from the saved previous value; if you remove amoire by hand, turn it back on in `/memory` or set `autoMemoryEnabled: true`). It imports nothing by itself: if there are earlier sessions, it prints the sentence that starts a migration (below).
```sh
sh -c "$(curl -fsSL https://raw.githubusercontent.com/hadongz/amoire/master/install.sh)"
```
This form keeps your terminal on stdin so the questions can read your answers (`curl ... | sh` also works when a terminal is available). Run `~/.amoire-app/bin/amoire setup` again at any time (it skips what is already set up) or `amoire setup --home /tmp/test-home` to try it without touching your own configs. Every edited file gets a `.bak-<time>` copy beside it.

**Uninstall** reverts what setup changed, using the record setup keeps in `~/.amoire/setup.json`: removes the `amoire` MCP entry (or restores the entry it replaced), restores Claude Code's `autoMemoryEnabled` to the value it had before setup, removes the Memory sections (restoring instruction files from backup when unchanged; edits you made after setup are kept), then asks whether to delete the migrated facts and lessons (your own verdicts stay), the `~/.amoire-app` install, and your `~/.amoire` memory folder (kept by default).
```sh
~/.amoire-app/bin/amoire uninstall
# or, from the same one-liner:
sh -c "$(curl -fsSL https://raw.githubusercontent.com/hadongz/amoire/master/install.sh)" sh --uninstall
```
`--yes` takes the default answers without asking (keeps memory unless `--purge-memory`). `--keep-app` keeps `~/.amoire-app`.

**Bring over what earlier sessions taught.** Which of it is worth keeping is a judgement, so an agent reads and you choose. Tell your agent:
```
Run `~/.amoire-app/bin/amoire migrate` and follow the steps it prints.
```
It reads one project at a time: your messages in Claude Code and OpenCode sessions, each with the end of what the agent had said before, and Claude Code's own memory files. Then it shows you a list, with your exact words, why each find is worth keeping, and which sessions gave nothing. You say which numbers to save. The command checks what an agent could get wrong: a quote must stand in your message, every session must be accounted for, and a find close to a saved record must say what it does to it. The sessions are only read, never changed.
- The model of the app you use sees the text of those sessions, also of the ones from other apps. Obvious passwords and keys are left out, but not every kind is recognised.
- A model may refuse some material, such as security work. Nothing is saved then; another model may do it.
- Claude Code deletes old sessions after a while, so do it soon. GitHub Copilot CLI's sessions can't be read yet.

**Fill in what older records lack.** A verdict must now say what failed or worked and which piece of work it was about; older ones may not. Tell your agent:
```
Run `~/.amoire-app/bin/amoire repair` and follow the steps it prints.
```
It finds the empty fields of one project, proposes what to put in, and you say which numbers to save. It fills only what is empty: your words, the outcomes, the scores and the descriptions can't be changed by it. What nothing in a record supports stays empty, with the reason, and is not asked about again. Whether a proposed text is true is for you to judge; the command can't tell.

**As a package**, in a folder of its own:
```sh
python3 -m venv ~/.amoire-app
~/.amoire-app/bin/pip install amoire
```
The memory is then in `~/.amoire`, not in `data/`, and an upgrade leaves it alone. Below, write `/full/path/to/.amoire-app/bin/amoire server` instead of `python3 .../server.py` (in a JSON file, `amoire` is the command and `server` its first argument), `amoire map` instead of `python3 app.py`, and `amoire` instead of `python3 memory.py`.

So the dashboard is `~/.amoire-app/bin/amoire map`, and an upgrade `~/.amoire-app/bin/pip install --upgrade amoire`; restart the map and open new sessions after it.

**From the source:**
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
      "command": ["python3", "/full/path/to/amoire/server.py"]
    }
  }
}
```
Add `"--hide-said"` to the command if the replies should leave out your literal words, for example because the model there is another company's.

**GitHub Copilot**, in `~/.copilot/mcp-config.json`:
```json
{
  "mcpServers": {
    "amoire": {
      "type": "stdio",
      "command": "python3",
      "args": ["/full/path/to/amoire/server.py"],
      "tools": ["*"]
    }
  }
}
```

**Any other app**: add a local (stdio) MCP server with the command `python3 /full/path/to/amoire/server.py`. The app's own name is noted on each record; `--client NAME` overrules it. Three things to check:
- The app must start the server in the project's folder. Ask the agent to call `recall`: the first line should name your project. If it says `Project: none`, set the server's working folder (often `cwd`).
- Some apps may not pass on the instructions amoire sends. Then add to the file your agent reads, such as `AGENTS.md`: "Call amoire's `recall` before starting a task, `feedback` when I comment on the work, and `remember` when I judge it."
- An app that runs in the cloud can't reach a memory on your computer.

Open a new session afterwards. Moving the folder means changing these paths.

## Use
Just work. The agent is told to call `recall` before a job you will judge, `feedback` before it fixes what you commented on, and `remember` when you judge it. You can also say "remember that ..." or "what do you know about ...".

| | |
|---|---|
| `python3 app.py` | the dashboard with the map, at http://127.0.0.1:4747. Leave it open: a new memory appears within seconds, with a ring until you click it. Above it the numbers, beside it the latest memories, the lessons by their results, and the core memories |
| `python3 memory.py list` | your memories with day and time, newest first; `--oldest` turns it around, `--all` takes every project. In the dashboard: **Table**, then click a column |
| `python3 memory.py --help` | everything else: search, general ideas, rules, sealed guesses, tidying up |
| `python3 memory.py ask "MATCH (l:Lesson)-[:PROVEN_BY]->(v:Verdict) RETURN l.title, count(v) AS n ORDER BY n DESC"` | your own question to the graph, in Cypher, read only |

A project is recognised by the name of its git repository. Two repositories with the same name share a memory.

Each memory keeps the time it was saved. Ones from before that was added have only their day.

## Reasoning
amoire has no model of its own: the agent does the thinking, amoire gives it the structure and keeps the results. All of it works through the four tools. The steps that come with `recall` and `feedback` are in `skills/`: general ones, the same for everyone, never written from your memory. Change them there if you like.

The same from the command line, and what only you decide:

| | |
|---|---|
| `memory.py feedback "your words"` | from your feedback to the general ideas behind it, each with its question, and the closest past cases |
| `memory.py chain ID` | from one idea to the ideas it helps or works against, two steps |
| `memory.py predict`, then `reveal` | the agent seals a guess before you judge; comparing it with your verdict shows what the memory lacks |
| `memory.py stats` | per piece of work the scores and faults; how often the complaints it expected were really yours; which lessons were shown, not followed, and right; whether the places named before showing held |
| `repair.py` | the empty fields of older records, for an agent to propose and you to choose |
| `memory.py sleep` | what tidying at a save does not cover: a report of look-alikes, cases that taught no general idea yet, and memories that led to bad results. It changes nothing |

An idea needs two cases, or your own word. A rule must say what would prove it wrong, and only you approve or reject it.

## How it works
- The memory is a graph in [Relate](https://pypi.org/project/relate-db/), in `data/graph`. No server: each save or lookup opens it for a moment. Many can read at once, writers wait for each other.
- `recall` finds what happened before with full-text search, then follows the links to the lessons it taught, because a lesson rarely uses the words of the job. The two best past events come in full, up to ten more as titles: the agent knows its job better than a search can, so it is asked to choose, and how many it opens is counted with the next verdict (`memory.py stats`). A record that was corrected comes with the correction after it, or with its title if that is long. A past event that shares only words found all over the project is left out.
- You gave no score? The agent reads your reply and saves its own reading, marked as such, never as your number.
- How strong a moment was = how good or bad it was × how unexpected. It only decides what gets attention: a strong one that also taught a lesson or idea becomes a core memory by itself, at most 5 per project, and the agent tells you. So does the last case of a complaint that came back in 3 pieces of work after its lesson was saved: it is no surprise any more, but it is the costly kind. It is shown at the jobs it fits. `memory.py core ID` adds one yourself, shown at every job, and with `--off` takes one off for good. How a lesson did so far is shown with it, for the agent to weigh.
- It tidies itself when something new is saved. If older records are close to the new one, by their rarer words or because both rest on the same record, the agent must first say whether each is replaced (no longer shown), corrected (still shown, with a pointer to what is right now) or still true. A verdict is never held up: your words are saved first, then the agent is asked about the facts they may have ended. Nothing is deleted, nothing fades just because it is old, and your own words give way only to something you said.
- How you tend to react to work is kept for all projects, once two verdicts show it or you said it. The agent gets it with `feedback`, when it reads your reply.
- Projects stay apart, except for lessons and ideas marked general. Whoever saves one must decide: say it without the project's words, with *when* it applies, or give the reason it stays. Other projects see only that general text, at most 2 per `recall`, and only when at least two words of the job match, up to four for a long one; words like "my" and "from" don't count. A verdict anywhere can mark them as helped or misled. On the map, dashed lines join them to one mark, "General lessons": available everywhere, not used everywhere.
- A fact or lesson may rest on a verdict from another project, written `project:id`. The map draws that link; `recall` in the other project does not follow it.
- Reading a lesson is not following it: papers find the same gap in agents ([2611.01718](https://arxiv.org/abs/2611.01718), [2606.13174](https://arxiv.org/abs/2606.13174)). So each lesson has a check, one yes/no question about the finished work, and `guess` is refused until the agent says for each lesson where the work shows it, why it was not applied, or why it does not fit. That a quote is really in the file proves the place exists, not that the lesson was followed well. An older lesson gets its check with `memory.py question ID "...?"`.
- A save counts only after it is read back the same. Your verdicts can't be altered or removed by a save.
- After each save a plain copy is written to `data/projects`, and one a day is kept in `data/backup`. If a program is stopped in the middle of a save, the graph may not open; the next program that needs it repairs that, and nothing that was reported as saved is lost. If it ever breaks for good: `python3 memory.py rebuild`.
- **`data/` is your memory.** Git ignores it. Back up the whole folder yourself (if you have a `settings.json`, the copies can't be read right without it), and don't share it.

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

## Tests
`.venv/bin/python -m unittest tests.test_server`

They use a temporary folder. `AMOIRE_DATA=/some/folder` does the same for the command, the server and the map: another memory, apart from yours.

**Did a change make it better?** `.venv/bin/python tests/bench.py` asks the code as it is now and the last commit the same questions, on a frozen copy of your memory, and says what got better and worse; `bench.py all` does it for every version in git, `bench.py OLD NEW` for any two. The first run freezes the questions in `data/bench`; `--freeze NAME` makes a new set when your memory has grown. About 40 seconds for a version it has not asked yet, no model, nothing leaves your computer. It measures whether the right record is shown, what is shown for nothing, whether a save names the record it makes outdated, and how long the replies are. What comes only as a title is counted apart, and what an agent then opens is not in the length. It can't tell whether the agent then does better work.

**Does the memory make the work better?** `tests/trial.py` does past jobs again, with and without amoire, from the commit they started at and with only what the memory knew then. You judge the results without knowing which is which. `trial.py jobs` lists what could be done again. Each job costs two runs of your agent, so it starts nothing by itself; `--pilot` first does only the side without amoire, to see whether there is anything to prevent. With 20 jobs a fall from 50 to 20% of repeated complaints would show in 90 of 100 tries, one to 35% only in 30 (simulated).

**Does an agent act on the lessons it is shown?** `tests/follow.py` gives a real agent the same invented jobs with two versions of amoire, and a program checks the finished file against each lesson. `follow.py pilot` first does 8 other jobs with the last commit: if hardly any lesson is broken there, a better version can't show it. `follow.py run` then does the comparison, two agent runs a job on your account, and says how small a difference it could have shown. Its lessons are ones a program can count, so it says nothing about taste or about your real work.

Two smaller checks read your own memory and change nothing: `tests/recall_check.py PROJECT` (does recall bring the right lesson, on the memory as it is now?) and `tests/skills_check.py` (are the texts in `skills/` still general?).

## The dashboard
Its source is in `ui/` (Svelte), `web/index.html` is built from it and committed, so only changing it needs Node: `cd ui && npm install`, then `npm run build` and `npm test`. `python3 ui/demo.py` shows it on an invented memory that keeps growing.

## Licence
[MIT](https://opensource.org/license/mit)
