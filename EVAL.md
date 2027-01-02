# Does amoire work?

What we measured, and the command behind each number.

| Question | Result |
|---|---|
| Do agents follow the lessons they get? | Yes: they broke **5 to 7%** of them, against **91 to 94%** without a memory |
| Does `recall` find a fitting lesson? | In **86%** of 63 past events. Always showing the same three lessons gives 68% |
| Is it fast? | One recall takes about **36 ms**, and amoire itself calls no model |

## Agents follow the lessons they get

`.venv/bin/python tests/follow.py house none setup --jobs 50` (it costs agent runs)

Real agents did small invented jobs, in a project with 29 lessons of which 8 or 9 fitted each job. A program checked the finished files, so nobody had to judge.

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
    title "Fitting lessons broken (%), lower is better"
    x-axis ["Haiku, no memory", "Haiku, amoire", "DeepSeek Flash, no memory", "DeepSeek Flash, amoire"]
    y-axis "Percent broken" 0 --> 100
    bar [91, 7, 94, 5]
```

| Model | No memory | amoire |
|---|---|---|
| Claude Haiku, in Claude Code | 310 of 340 broken (40 jobs) | 29 of 425 broken (50 jobs) |
| DeepSeek Flash, in OpenCode | 65 of 69 broken (8 jobs) | 6 of 129 broken (15 jobs) |

The Haiku jobs with amoire are from the newest run, on 2027-01-02. An earlier run, the one the jobs without a memory come from, gave 16 of 425 (4%). The DeepSeek runs used a program of their own that is not in this repository.

A plain notes file with the same 29 lessons did about as well (6% broken with Haiku, 3% with DeepSeek Flash). So this shows that lessons work when they reach the agent, and that amoire gets them there. It does not show that amoire beats a short notes file.

## `recall` finds a fitting lesson

`.venv/bin/python tests/bench.py` (free, on your own memory; `--freeze NAME` first)

One past event at a time is hidden, and `recall` is asked for it. Right: it shows at least one lesson that belongs to that event.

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
    title "Right lesson shown (%), higher is better"
    x-axis ["Same three lessons always", "amoire"]
    y-axis "Percent of 63 events" 0 --> 100
    bar [68.3, 85.7]
```

It found one in 54 of 63, whether asked by the event's title or by its description. This is one real memory, and agents that had seen the replies of `recall` made the links between events and lessons, which favours it.

## It is fast

One recall takes about 36 ms on average in the newest run, and took 19 to 55 ms in earlier ones. amoire needs no account and no API key, and calls no model to search.

## It is tested

All 232 Python tests (`.venv/bin/python -m unittest tests.test_server`) and all 17 tests of the page (`npm test` in `ui/`) pass.

