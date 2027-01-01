# Does amoire work?

What was measured, how, and what is still open. Every section names the command that gives its numbers.

| Question | Result | How sure |
|---|---|---|
| Do agents follow the lessons they get? | In small invented jobs they broke **4 to 5%** of them, against **91 to 94%** without a memory | Clear against no memory, on two models. A plain notes file does as well: 6% and 3% |
| Does `recall` find a fitting lesson? | In **85 to 88%** of 48 past events; always showing the same three lessons gives 60% | Better than that baseline, on one small real memory. On a newer copy the lead is smaller: 86 against 68% |
| Is real work better? | **32%** faults with amoire, **46%** without, in 20 jobs judged blind by amoire's author | Promising, **not proven**: chance alone gives this in 20% of cases |
| Can a model replace your judgement? | DeepSeek Flash caught **13 to 19%** of the faults the user saw | A clear no for this model |
| Do lessons reach other projects? | **4 of 58** fitting ones were shown | The weakest part; two models made the marks |
| Is it fast? | One recall takes **19 to 55 ms** | Measured in six runs |

## Agents follow the lessons they get

`.venv/bin/python tests/follow.py house none notes setup --jobs 50` (model: Haiku; it costs agent runs)

Fifty invented jobs, graded by a program against the finished files. Each job had 8 or 9 fitting lessons among 29, 425 fitting ones in all. The chart shows how many of them the agent broke: without a memory, with the same lessons in a plain notes file, and with amoire as setup installs it in Claude Code.

```mermaid
---
config:
  xyChart:
    height: 254
    showDataLabel: true
  themeVariables:
    xyChart:
      plotColorPalette: "#257de0"
---
xychart-beta horizontal
    title "Fitting lessons broken (%), lower is better"
    x-axis ["No memory", "Plain notes file", "amoire"]
    y-axis "Percent broken" 0 --> 100
    bar [91, 6, 4]
```

Broken: 310 of 340 with no memory (40 of the jobs), 24 of 425 with a notes file, 16 of 425 with amoire. The lead over the notes file can be luck: the 95% range goes from 5 points fewer broken to 1 more, and chance alone gives this in 27% of cases. Fifty jobs show a gap of about 4 points in 8 of 10 tries, so smaller ones can be missed.

### The same test on a second model

DeepSeek Flash in OpenCode, with the same jobs, lessons and checking program, and amoire as setup installs it there.

```mermaid
---
config:
  xyChart:
    height: 254
    showDataLabel: true
  themeVariables:
    xyChart:
      plotColorPalette: "#257de0"
---
xychart-beta horizontal
    title "Fitting lessons broken (%), DeepSeek Flash, lower is better"
    x-axis ["No memory", "Plain notes file", "amoire"]
    y-axis "Percent broken" 0 --> 100
    bar [94, 3, 5]
```

Broken: 65 of 69 with no memory (8 jobs), 4 of 129 with a notes file and 6 of 129 with amoire (the same 15 jobs). Against no memory the gap is clear: amoire did better in 8 of 8 jobs, and chance alone gives this in under 1% of cases. Against the notes file it is not: chance alone gives this in 37% of cases. The test was planned for 20 jobs and ended at 15 because the credit ran out, not because of the results. The program that ran it is not in the repository.

So the lessons work when they arrive, on both models, and for 29 short ones a notes file delivers them as well as amoire does.

What this does not show:
- The jobs are small, of one prompt each, and test rules a program can check, such as line width, not taste or real work.
- All 29 lessons fit in what a hook may give in Claude Code, 10,000 characters. More were not tested.
- The short versions of long lessons and the lessons for subagents were added after this run.
- In Copilot the lessons come from the hook and again from `recall`. That was not run there.

## Real work: fewer faults, not proven yet

`.venv/bin/python tests/trial.py score` (model: DeepSeek Flash in OpenCode; it costs agent runs)

Twenty new writing jobs in a real project, each done once with amoire and once without. The user, who is also amoire's author, judged all 40 texts without being told which was which, on five faults they had complained about before; a program checked a sixth, the length.

```mermaid
---
config:
  xyChart:
    height: 206
    showDataLabel: true
  themeVariables:
    xyChart:
      plotColorPalette: "#257de0"
---
xychart-beta horizontal
    title "Faults the texts still had (%), lower is better"
    x-axis ["Without amoire", "With amoire"]
    y-axis "Percent of 120 checks" 0 --> 100
    bar [46, 32]
```

With amoire 38 of 120 checks found a fault, without it 55. It did better in 8 jobs and worse in 7. Five jobs were equal. **Not proven:** the test asked for 20 points fewer faults and got 14, and chance alone gives a gap this big in 20% of cases. The limit was 5%. At this gap about 80 jobs would be needed (calculated).

- The biggest differences were in length (1 text too long against 6), weak openings (8 against 12), unexplained terms (8 against 12) and weak stories (6 against 10). Each is too small a count to prove anything alone.
- Two faults did not change: listing facts instead of answering why (8 and 8), and lines that make no sense (7 and 7).
- It was one model, one kind of work and one judge. The lessons came from `recall` only, without the hook. The jobs were new ones, not past jobs done again.

## Why you stay the judge

amoire keeps your verdicts instead of letting an agent grade itself. This test shows why. DeepSeek Flash marked the same 40 texts, twice, on the user's five questions. It then did so again after reading four other texts with the user's own answers. To pass, it had to catch at least 70% of the faults the user marked and wrongly flag at most 30% of what the user found fine.

| | Faults caught | Wrongly flagged |
|---|---|---|
| Without examples | 23 of 172 (13%) | 11 of 228 (5%) |
| With four examples | 33 of 172 (19%) | 19 of 228 (8%) |

Both failed, and the gain from the examples can be chance. The counts cover both runs, so each answer of the user counts twice. The model called nearly everything fine, so its own "checked, ok" says little about faults of taste. A stronger model or more examples were not tried, nor was it measured how steady the user's own answers are.

## `recall` finds a fitting lesson in 85 to 88% of cases

`.venv/bin/python tests/bench.py --set 2026-12-31` gives the numbers of this section, "Saving" and "Size", measured on 2027-01-01 on a memory of 30 lessons and ideas in two projects, as it was the day before. The older searches further down are marked.

One past event at a time is hidden, and `recall` is asked for it by its title or by its description. Right: it shows at least one lesson that belongs to that event.

```mermaid
---
config:
  xyChart:
    height: 254
    showDataLabel: true
  themeVariables:
    xyChart:
      plotColorPalette: "#257de0"
---
xychart-beta horizontal
    title "Right lesson shown (%), higher is better"
    x-axis ["Same three lessons always", "Asked by title", "Asked by description"]
    y-axis "Percent of 48 events" 0 --> 100
    bar [60.4, 85.4, 87.5]
```

41 of 48 by title and 42 by description; with so few events the true rate can lie anywhere from 73 to 95%. How to read it:
- A reply shows about a third of the project's lessons. As many picked at random would hit in 47 to 48%.
- One of the two projects has only 3 lessons and hit every time. The other, with 27, hit in 27 and 28 of 34 (79 and 82%).
- On a newer copy of the memory (`--set 2027-01-02`, 63 events) it hit in 85.7% both ways, but there the same three lessons always already give 68.3%. So the lead is smaller than the chart shows.
- The links between events and lessons were made by agents that had seen the replies of `recall`, which favours it.

### Lessons from other projects

`.venv/bin/python tests/bench.py --set 2027-01-02`, measured on 2027-01-02

Lessons can also come from another project, when they fit the job. Two models marked, each alone and without seeing what `recall` shows, which lessons of other projects fit 83 real questions. A lesson counts as fitting if both said so.

```mermaid
---
config:
  xyChart:
    height: 254
    showDataLabel: true
  themeVariables:
    xyChart:
      plotColorPalette: "#257de0"
---
xychart-beta horizontal
    title "Lessons from other projects, over 83 questions"
    x-axis ["Fit the job", "Fit and shown", "Shown but don't fit"]
    y-axis "Lessons" 0 --> 60
    bar [58, 4, 21]
```

This is the weakest part: 4 of the 58 fitting lessons were shown, and 21 others. Four of those 21 were marked as fitting by one model only. None of 384 other ways to compare words found more without showing more wrong ones. The marks come from models and not from the user, and one lesson makes up over a quarter of the fitting ones. An older count, on another memory with one agent's marks, had 4 of 29 shown over 27 jobs.

### Older searches

The next two charts come from an earlier, larger memory. Its questions no longer exist, so they can't be run again, and the code has changed since.

32 real searches from earlier work, with every past case shown marked as useful or not. The best two cases come in full, up to ten more by title only.

```mermaid
---
config:
  xyChart:
    height: 302
    showDataLabel: true
  themeVariables:
    xyChart:
      plotColorPalette: "#257de0"
---
xychart-beta horizontal
    title "Past cases shown in 32 real searches"
    x-axis ["Useful, in full", "No use, in full", "Useful, by title", "No use, by title"]
    y-axis "Cases" 0 --> 120
    bar [87, 51, 79, 97]
```

Of the 96 cases that are right on the point, this many are within reach:

```mermaid
---
config:
  xyChart:
    height: 254
    showDataLabel: true
  themeVariables:
    xyChart:
      plotColorPalette: "#257de0"
---
xychart-beta horizontal
    title "Cases right on the point, of 96 that exist"
    x-axis ["In full", "And titles", "And other lessons"]
    y-axis "Cases" 0 --> 100
    bar [50, 79, 90]
```

Each bar includes the one above it. A title only helps if the agent opens it, and so far few do: 29 of the 211 titles listed in real sessions were opened. A verdict's title now says why it ended so; whether agents open more since then is not measured yet. One agent made the marks, so they can favour how that agent wrote the links.

## Saving

```mermaid
---
config:
  xyChart:
    height: 206
    showDataLabel: true
  themeVariables:
    xyChart:
      plotColorPalette: "#257de0"
---
xychart-beta horizontal
    title "What happens at a save (%)"
    x-axis ["Outdated named, normal work", "Outdated named, clean-ups", "Stopped for nothing"]
    y-axis "Percent" 0 --> 100
    bar [86, 10, 12]
```

When a new record makes an older one outdated, `remember` should name the older one (higher is better):
- **In normal work it named 6 of 7.** With so few, the true rate can lie anywhere from 49 to 97%.
- **In one-off clean-ups of the memory itself it named 1 of 10.** There a new fact mostly corrects older verdicts, and `remember` compares a fact only with older facts.

Together that is 7 of 17. Which saves were clean-ups was decided afterwards, by reading them. Saves stopped although nothing old was replaced: 6 of 51 (lower is better).

## Size

```mermaid
---
config:
  xyChart:
    height: 206
    showDataLabel: true
  themeVariables:
    xyChart:
      plotColorPalette: "#257de0"
---
xychart-beta horizontal
    title "Letters the agent has to read, lower is better"
    x-axis ["Every session", "First reply"]
    y-axis "Thousand letters" 0 --> 20
    bar [9.1, 16.8]
```

"Every session" is what an app loads before any reply: the instructions and the tool descriptions. In Claude Code the hook adds the project's lessons, at most 10,000 characters.

A first reply grows with the memory. Where the hook has given them already, `recall` leaves them out: in the invented jobs above a first reply was then 3,800 letters. In later replies a record that was sent in full comes back as a title; how much shorter that makes them was not measured this time.

One recall takes 19 to 55 ms (six runs, one version each).

## Tests

All 225 Python tests pass (`.venv/bin/python -m unittest tests.test_server`), and all 17 of the page (`npm test` in `ui/`).

## Still open

Whether past jobs, done again, go better with amoire; whether other models or other kinds of work gain more; and what the hook adds on real work. No outside model or third-party benchmark has scored this version.
