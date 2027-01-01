# amoire

[![PyPI](https://img.shields.io/pypi/v/amoire)](https://pypi.org/project/amoire/)
[![CI](https://github.com/hadongz/amoire/actions/workflows/release.yml/badge.svg?branch=master)](https://github.com/hadongz/amoire/actions/workflows/release.yml?query=branch%3Amaster)
[![CodeQL](https://github.com/hadongz/amoire/actions/workflows/codeql.yml/badge.svg?branch=master)](https://github.com/hadongz/amoire/actions/workflows/codeql.yml?query=branch%3Amaster)
[![MCP scan](https://github.com/hadongz/amoire/actions/workflows/mcp-scan.yml/badge.svg?branch=master)](https://github.com/hadongz/amoire/actions/workflows/mcp-scan.yml?query=branch%3Amaster)
![Python 3.9+](https://img.shields.io/badge/python-3.9%2B-blue)
![macOS and Linux](https://img.shields.io/badge/platform-macOS%20%7C%20Linux-lightgrey)
[![License: MIT](https://img.shields.io/pypi/l/amoire)](https://github.com/hadongz/amoire/blob/master/LICENSE)

![](https://raw.githubusercontent.com/hadongz/amoire/master/docs/dashboard.png)

A memory for AI agents that stays on your computer. It keeps what you said about their work, the lessons from it, and facts that stay true. Every agent app you connect uses the same memory, and each project has its own part of it.

Agents forget what you told them last week, and they easily ignore a note even when they can read it. So amoire also tells them when to use what it keeps:

- Before a job, the agent gets the lessons that fit, and what happened when they were learned.
- Before a step that is costly to redo, it sees how similar choices ended and has to tell you what is different this time.
- Before it shows you work, it sees your open complaints and is told to check each lesson on the result.
- When it claims a fix, it has to say whether a check saw the fault before and no longer does, or whether you have to look yourself.
- After your verdict, it has to say which lessons helped, which misled and which it ignored. The next agent sees that beside the lesson.

You need no account and no API key. amoire itself sends nothing anywhere, but what an agent looks up goes to the model your app uses.

It works with any agent app that can start a local MCP server (stdio) and call its tools, whatever the model. The agent has to call the tools by itself, and amoire can't force it to.

## Install

You need Python 3.9 or newer, on macOS or Linux.

```sh
sh -c "$(curl -fsSL https://raw.githubusercontent.com/hadongz/amoire/master/install.sh)"
```

This installs amoire into `~/.amoire-app` and starts a setup wizard. The wizard finds Claude Code, OpenCode, GitHub Copilot CLI and Codex, and asks before each of these:

1. Add amoire's MCP server to the apps it found.
2. Add a Memory section to their global instructions, which makes amoire their main memory.
3. Turn off Claude Code's own auto memory.
4. Add a hook that gives the agent the project's lessons without a call to `recall`. In Codex it works only after you trust it: open `codex` and type `/hooks`. [What the hook sends](#what-the-hook-sends) has the details.

OpenCode reads Claude Code's `CLAUDE.md` when it has no `AGENTS.md` of its own, so one section then serves both. In Codex the section goes into `AGENTS.md`, or into `AGENTS.override.md` if that file has anything in it.

Every file it edits gets a `.bak-<time>` copy beside it, and `amoire uninstall` puts them back. Open a new session in your app afterwards.

To run the wizard again, use `~/.amoire-app/bin/amoire setup`; it skips what is already done. Add `--home /tmp/test-home` to try it without touching your own configs.

### Without the wizard

```sh
python3 -m venv ~/.amoire-app
~/.amoire-app/bin/pip install amoire
```

Then add a local (stdio) MCP server to your app, with the command `/full/path/to/.amoire-app/bin/amoire` and the argument `server`.

Claude Code, for all projects:

```sh
claude mcp add amoire -s user -- ~/.amoire-app/bin/amoire server
```

OpenCode, in `~/.config/opencode/opencode.json`:

```json
"mcp": {
  "servers": {
    "amoire": {
      "type": "local",
      "command": ["/full/path/to/.amoire-app/bin/amoire", "server"]
    }
  }
}
```

GitHub Copilot, in `~/.copilot/mcp-config.json`:

```json
{
  "mcpServers": {
    "amoire": {
      "type": "stdio",
      "command": "/full/path/to/.amoire-app/bin/amoire",
      "args": ["server"],
      "tools": ["*"]
    }
  }
}
```

Codex, in `~/.codex/config.toml`:

```toml
[mcp_servers.amoire]
command = "/full/path/to/.amoire-app/bin/amoire"
args = ["server"]
```

For any other app, check three things:

- The app must start the server in the project's folder. Ask the agent to call `recall`: the first line should name your project. If it says `Project: none`, set the server's working folder (often `cwd`).
- Some apps may not pass on the instructions amoire sends. Then add this to the file your agent reads, such as `AGENTS.md`: "Call amoire's `recall` before starting a task, `feedback` when I comment on the work, and `remember` when I judge it."
- An app that runs in the cloud can't reach a memory on your computer.

The server takes two options:

- `--hide-said` leaves your exact words out of the replies, for example when an app uses a model you don't want to show them to. Setup keeps the option when you run it again, and applies it to that app's hook too.
- `--client NAME` changes the app name saved with each record.

### From the source

```sh
git clone https://github.com/hadongz/amoire
cd amoire
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
claude mcp add amoire -s user -- "$PWD/.venv/bin/python" "$PWD/src/amoire/server.py"
```

The memory is then in `data/` inside that folder, not in `~/.amoire`. If you move the folder, change the path in your app too.

### Upgrade and uninstall

```sh
~/.amoire-app/bin/pip install --upgrade amoire
~/.amoire-app/bin/amoire uninstall
```

An upgrade leaves your memory alone. Restart the dashboard and open new sessions after it.

Uninstall puts back what setup changed, including Claude Code's auto memory setting. It uses the record that setup keeps in `~/.amoire/setup.json`, and leaves edits you made to the instruction files since then. After that it asks whether to delete:

- the facts and lessons you brought over from earlier sessions (your verdicts stay)
- the app
- the memory folder `~/.amoire`

| Option | What it does |
|---|---|
| `--yes` | takes the default answers: deletes the app, keeps your memories |
| `--keep-app` | keeps the app |
| `--purge-memory` | deletes all your memories |

If uninstall can't read a config file, for example because of a comment in it, it says so and keeps the app and its record, so you can run it again. If you remove amoire by hand instead, turn Claude Code's auto memory back on in `/memory`.

## Use

Work as you always do. The agent is told when to call the three tools:

| Tool | When | What happens |
|---|---|---|
| `recall` | before a job you will judge | it gets the lessons, past verdicts and facts that fit, your open complaints, and a few steps to think through. Before a costly step it also gets up to three similar choices |
| `feedback` | when you comment, before it fixes anything | it gets the general ideas behind your earlier feedback, each with a question to ask of the whole work |
| `remember` | when you judge the work | it saves your verdict, each thing you want changed, a fact, a lesson or an idea. The agent may word the record, but your exact words are kept with it |

You can also say "remember that ..." or "what do you know about ...".

A project is recognised by the name of its git repository, so two repositories with the same name share a memory.

### The dashboard

`~/.amoire-app/bin/amoire map` opens it at http://127.0.0.1:4747. New memories appear within seconds, with a ring on the map until you click them.

| Option | What it does |
|---|---|
| `--detach` | keeps it running in the background. It prints the process id; stop it with `kill PID` |
| `--restart` | first stops a dashboard that already runs on that port |
| `--no-open` | doesn't open the browser |

| Page | What it answers |
|---|---|
| Map | what is there, and what belongs together; the newest memories stand beside it |
| Memories | everything in one table: sort it, or keep one kind |
| Complaints | what you wanted changed, in your own words. An agent can only claim a fix: a complaint stays open until you close it, here or by telling an agent. **Checked** means that a check saw the fault in the version you turned down and no longer does; for the rest **you have to look**. If you say it again, it opens again and counts how often |
| Choices | what agents asked before a costly step, which way they went, and how the work ended. Only you say whether the choice itself was good or bad, here or by telling an agent |
| Lessons | which lessons helped, which misled, and which fitted but were not followed |
| Scores | how good you found the work, and whether later rounds of one piece got better |
| Scan | choices that still wait for a verdict, and records with something wrong. A choice closes by itself after a day without a verdict; you can also link or close it here |

The project filter and the search work on every page. Click a row to open it beside the list. The button to the right of the search hides the map's side bar. The page only writes when you judge, link or close a choice, close or reopen a complaint, or keep a record as it is.

On the map every project is a cluster. Lessons are blue circles, verdicts orange squares and facts green triangles. A red cross is work that went wrong: you scored it 5 or lower, or turned it down. Asking for improvements alone doesn't count as wrong. General lessons, which other projects can use too, are joined to the ring in the middle. Drag to turn the map and scroll to zoom. Click a memory to see what it is linked to, and press Esc to go back.

### The command line

| Command | What it does |
|---|---|
| `amoire list` | your memories, newest first. `--oldest` turns it around, `--all` takes every project |
| `amoire feedback "your words"` | the general ideas behind your feedback, and the closest past cases |
| `amoire stats` | scores and faults per piece of work, which lessons were shown but not followed, and how many fixes an agent called checked came back |
| `amoire sleep` | a report of look-alikes, cases that taught nothing yet, and memories that led to bad results. It changes nothing |
| `amoire ask "MATCH (l:Lesson) RETURN l.title"` | your own question to the graph, in Cypher, read only |
| `amoire --help` | everything else: search, general ideas, rules, tidying up |

`amoire` is `~/.amoire-app/bin/amoire`. From the source, use `.venv/bin/python src/amoire/memory.py` instead, and `src/amoire/app.py` for the dashboard.

## Bring over earlier sessions

An agent reads your old sessions and you choose what to keep. Tell your agent:

```
Run `~/.amoire-app/bin/amoire migrate` and follow the steps it prints.
```

It reads one project at a time: your messages in Claude Code, OpenCode and Codex, each with the end of the agent's message before it, and Claude Code's memory files. Then it shows you a numbered list with your exact words and why each one is worth keeping, and you say which numbers to save. The command checks that every quote is really in your message and that no session was skipped. It never changes the sessions.

- The model of your app sees the text of those sessions, including those from other apps. Obvious passwords and keys are left out, but not every kind is recognised.
- A model may refuse some material, such as security work. Then nothing is saved, and you can try another model.
- Claude Code deletes old sessions after a while, so do it soon.
- GitHub Copilot CLI's sessions can't be read yet.

Records from older versions may lack fields that are required now. `amoire repair` works the same way: the agent proposes, you choose. It fills only what is empty, and can't change your words, the scores or the outcomes. The command can't tell whether a proposed text is true, so read before you say yes.

## How it works

amoire has no model of its own. The agent does the thinking; amoire gives it the steps and keeps the results. The steps are in `skills/`, the same for everyone, and you can change them.

### Finding

`recall` searches your past verdicts, then follows their links to the lessons they taught, because a lesson rarely uses the words of the job. The two best past events come in full and up to ten more as titles, which the agent can open. So a title has to hold the point in at most eight words; `amoire title e002 "..."` changes one. Once a session it also gets the project's other lessons, up to 30.

Before a costly step, `recall` gives up to three similar choices. Those you judged yourself come first, and one place is kept for a warning. A mark for the work never counts as a mark for the choice: "good choice, bad result" is saved as both. The agent is told to save a verdict when you say something positive or negative, and it may ask you if a choice was good. If it saves your words only as a fact, `remember` reminds it that its choice is still open.

### What the hook sends

The hook gives the agent every lesson of the project with its check:

| App | When |
|---|---|
| Claude Code, Codex | once a session, again after a compaction, an hour or a changed lesson, and to each subagent when it starts |
| OpenCode | with each request, because it builds the system prompt anew every time; the text stays the same until a lesson changes, so that the provider's cache of the chat keeps working |
| Copilot | when a session starts, again with the first prompt after a compaction, an hour or a changed lesson, and to each subagent except `general-purpose`, for which it runs no hook. Written from its documentation, not yet run in Copilot itself |

Up to three lessons come first if the agent skipped them last time and the work then failed. They stay there until an agent follows them again.

Below the lessons stand the facts, by id and title, a line for each kind of work. A prompt such as "go ahead" has no words to search with, but the agent knows what it is working on and opens that line with one `recall`. What it opens comes as a page: what to do, where it went wrong before in your words, and what belongs with it. `amoire get` still prints every field and link.

There is room for about 9,650 characters. If the lessons need more, those that fit the prompt go first, then those that rest on three or more pieces of work, then the newest, and the agent gets the first of the others by title, to open with `recall`. In Claude Code, Codex and Copilot, a later prompt about something else brings up to ten more; in OpenCode the first choice stays for the whole chat. A lesson longer than 250 characters has a short version for the hook; `recall` gives the whole.

### Following

Reading a lesson is not following it, and papers find the same gap in agents ([2611.01718](https://arxiv.org/abs/2611.01718), [2606.13174](https://arxiv.org/abs/2606.13174)). So each lesson has a check, a yes/no question about the finished work. The agent is told to answer it before it shows you the work. After your verdict it has to say what became of each lesson: it helped, misled, was not followed or did not fit.

amoire can't tell whether an agent really did a check. We removed a tool that had agents report their checks first: they nearly always reported success, and invented jobs went as well without it.

### Judging

Your verdict outranks the agent's word: if the work missed a lesson, that lesson did not help. If you give no score, the agent reads your reply and saves its own reading, marked as such. Results are shown beside a lesson but don't move it up or down. amoire asks the agent again before it saves a score that is not in your words, or a lesson that supposedly helped on work you found bad. "Can't tell" is an answer too.

A verdict is never rewritten. If it says something wrong, you add a correction that counts instead:

```sh
amoire mark e002 l001 did_not_fit --said "..."      # what became of a lesson
amoire mark e002 score not_said --why "..."         # a score you never gave
```

When a fault comes back after its lesson was saved, the agent is told how often, and asked to propose a check that can fail.

A phase of a larger piece of work is written `checkout/design`. Asking for `checkout` finds it too. As proof that a lesson works, the checkout counts once, however many phases and rounds it had.

### Tidying

When a new record is close to an older one, the agent has to say whether the older one is replaced, corrected or still true. Until then the new record waits as a draft in that session, and the reply says it is not saved yet. A replaced record is hidden, but nothing is deleted, and nothing fades because it is old. Only something you said can replace your own words. An idea needs two cases or your word, and only you approve or reject a rule.

### Between projects

Projects stay apart, except for lessons and ideas marked as general, which are written without the project's words. Another project sees at most two of those per `recall`, and only when they fit the job. How you tend to react to work is kept for all projects.

### Storage

The memory is a graph in [Relate](https://pypi.org/project/relate-db/), a database that needs no server. Many programs can read at once; writers wait for each other. A save counts only after it is read back the same, and amoire refuses to write anything that looks like a password or key.

| In the memory folder | What it is |
|---|---|
| `projects` | a plain copy of every project, written after each save |
| `choices.jsonl` | the choices agents asked about, and what you said of them |
| `complaints.jsonl` | your complaints, with every claim, close and return |
| `backup` | one copy a day of all three |
| `schema.json` | the format version, so an older amoire refuses to write to a newer memory |

If the graph ever breaks for good, `amoire rebuild` makes it again from the copies.

**The folder `~/.amoire` (or `data/`) is your memory.** Back it up yourself, and don't share it. If you have a `settings.json`, include it: the copies can't be read right without it.

## Settings

All optional, in `settings.json` in the memory folder, by project name:

```json
{
  "my-project": {
    "copy": "~/code/my-project/memory.jsonl",
    "areas": ["design", "code", "all"],
    "part": "page"
  }
}
```

- `copy`: one more copy after every save, so that the project's git backs it up.
- `areas`: the only areas allowed.
- `part`: what a piece of work is called there. It also becomes an option of the command (`--page`).

## Development

```sh
.venv/bin/python -m unittest tests.test_server
```

The tests use a temporary folder. `AMOIRE_DATA=/some/folder` does the same for the command, the server and the dashboard.

Four tools answer different questions about a change:

- `tests/bench.py`: does `recall` find the right record, and how long are the replies? It compares the code as it is now with the last commit, on a frozen copy of your memory. It calls no model and takes under a minute. It can't tell whether an agent then does better work.
- `tests/trial.py`: does the memory make the work better? An agent does past jobs again, with and without amoire, and you judge the results without knowing which is which. Each job costs two agent runs. With 20 jobs, a fall from 50 to 20% of repeated complaints would show in 90 of 100 tries, one to 35% in only 30 (simulated).
- `tests/follow.py`: does an agent act on the lessons it is shown? An agent does invented jobs with two versions of amoire, and a program checks each lesson. `follow.py house` compares amoire with a plain notes file. It also costs agent runs, and says nothing about taste or about your real work.
- `tests/placebo.py`: do the words `recall` adds before a costly step help, or only the pause? The same invented jobs with the old words, the new ones, general questions of the same length, and three short questions about evidence. A program checks whether the riskiest part was made first. It costs agent runs, so nothing starts without `--go`, and it stops at $4 unless you say otherwise.

The top of each file explains the rest. Two smaller checks read your memory and change nothing: `tests/recall_check.py PROJECT` and `tests/skills_check.py`. `EVAL.md` collects the measured results, the commands that produced them, and what is still unproven.

The dashboard's source is in `ui/` (Svelte and Tailwind CSS). The built page, `web/index.html`, is committed, so only changing it needs Node: `cd ui && npm install`, then `npm run build` and `npm test`. `python3 ui/demo.py` shows it on an invented memory that keeps growing.

## Licence

[MIT](https://opensource.org/license/mit)
