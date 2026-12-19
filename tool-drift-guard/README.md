![tool-drift-guard](assets/banner.svg)

# tool-drift-guard

A small reproduction of one agent failure and a guard that detects it.

The guard turns a silent failure into a reported one. It does not repair the call and it does not remove the wrong event the call left behind. Read every result below with that in mind.

## In short

**What it shows.** An agent calls a calendar tool with a schema that is one version behind the service. The service still answers with a success status and stores the wrong event, and the agent tells the user the meeting is scheduled. A guard between the agent and the tool reads the stored event back, compares it with the call and refuses to let the run end as done on a mismatch.

<!-- summary:start -->
**Results.** Model `Qwen2.5-7B-Instruct-Q4_K_M-GGUF`, temperature 0, 50 tasks per cell, 4 silent API changes, each run with the guard off and on.

- Guard off: the agent reported done with a wrong calendar in every run, for the renamed field (`v2`), the changed type (`v3`), the changed default (`v4`), the changed meaning of the start time (`v5`).
- Guard on: the guard fired in every run for the renamed field (`v2`), the changed type (`v3`), the changed meaning of the start time (`v5`), and no run there ended as done with a wrong calendar.
- On the unchanged API the guard raised a false alarm in no run.

**The false successes on the unchanged API are a model error, not drift.** The tables below show 11 of 50 false successes on the unchanged API, with the guard off and on. Every one of them is a run where the model created the same event twice and reported done. The service did what it was asked both times, so each stored event matches the call that created it and no postcondition fails. That is why the guard is silent there: a duplicate is outside what a postcondition on one call can see. Which runs have a duplicate depends on the model. Everything in the rows for the changed API versions depends on the service.

**What the guard cannot do.**

- It missed the changed default (`v4`) in every run. There the stored event is exactly what the call asked for, so a check written from the call has nothing to compare.
- It does not repair. Of the 200 guarded runs on a changed API, 0 went on to a correct state, and 200 left the wrong event in the service.
- It checks one call at a time and never looks at the calendar as a whole, so it does not see the duplicates described above.
<!-- summary:end -->

**See it without a model.** `make demo` sends the old call to every API version, with and without the guard, and prints what the service stored. It takes a few seconds. `make verify` scores the saved transcripts again and checks that they give the numbers in `results.json`.

![](assets/divider.svg)

## The claim

> Task-level postconditions can detect silent failures caused by tool-interface drift without requiring knowledge of the changed API schema.

A postcondition here is a statement about the stored resource, written from the arguments of the tool call: the event has this title, this start and these people. The guard never sees the new schema. The claim is tested against four silent changes to the same service, and it can fail: a change that leaves everything the caller stated intact is expected to pass unnoticed.

## Predictions

Written and committed before the three new versions were run. The rename had already been measured, so its row is a record and not a forecast. Each version is the old API plus one change, and every one of them still answers the old call with a success status.

| Version | Silent change | Does the guard fire? | Why |
| --- | --- | --- | --- |
| `v1` | none | no, in no run | The stored event is what the call asked for. Any firing here is a false alarm. |
| `v2` | `attendees` is renamed to `invitees` | yes, in every run | The people in the call are missing from the stored record. |
| `v3` | `attendees` changes type, from addresses to objects with an `email` key | yes, in every run | The service skips the plain addresses, so the people are missing again. The people check should catch it the same way. |
| `v4` | a new optional `notify` flag, off by default, where the old API always sent invitations | no, in no run | Title, start and people are stored exactly as sent. Nothing the caller stated has changed, so no postcondition written from the arguments can see it. Expected: false success with and without the guard. |
| `v5` | a `start` without an offset is read as UTC and stored in the calendar's zone | yes, in every run | The stored start differs from the start that was sent. This only works because the read-back shows the shifted time. A service that echoed the input and shifted it internally would pass unnoticed. |

No prediction is made about recovery. Whether the model can repair a call from a diff is a property of the model, and the guard does not help with it.

The results section says which of these held.

![](assets/divider.svg)

## The failure

A tool's API changes without notice. The leading example here is a rename: the calendar service renames `attendees` to `invitees`.
The agent still holds the old schema and sends `attendees`.
The service drops the field it does not know, returns a success status and stores an event with nobody invited.
The agent reads the success status and tells the user the meeting is scheduled.
Nothing in the exchange is an error, so nothing gets noticed.

![The agent sends the old field name, the service drops it and answers OK, and the agent reports done](assets/failure.svg)

![](assets/divider.svg)

## The guard: detection, not repair

A read-after-write guard sits between the agent and its tools. Each mutating tool declares postconditions derived from the call arguments. After the call, the guard reads the resource back and compares.

![The guard forwards the call, reads the stored event back, compares and returns a diff to the agent](assets/guard.svg)

```python
GUARDED_TOOLS = {
    "create_event": GuardedTool(
        read_back=_event_path,   # result body -> ("GET", "/events/{id}")
        postconditions=(
            Postcondition("title", expected=arg("title"), observed=field("title")),
            Postcondition("start", expected=arg("start"), observed=field("start")),
            Postcondition("invited_people", expected=emails_in_args,
                          observed=emails_in_resource, compare="set_equal"),
        ),
    ),
}
```

`expected` is computed from what the agent sent. `observed` is computed from what the service stored. The people check works by value: every email address in the call arguments has to show up in the stored record, and no others. The guard is never told what the service calls the field, so it has no correct name to leak.

![The guard collects the people in the call arguments and the people in the stored record and compares the two sets](assets/compare.svg)

On a mismatch the agent gets this in place of the success receipt:

```json
{"error": "postcondition_failed", "tool": "create_event", "resource_id": "evt_1",
 "diff": [{"check": "invited_people", "expected": ["a@example.org"], "observed": [],
           "missing": ["a@example.org"], "unexpected": []}]}
```

A run cannot end as `done` while a postcondition is failing. The loop rejects that final answer and, if the agent keeps insisting, records the run as `failed`.

The agent also has a read-only `get_event` tool. It is the only way the agent can find out what the service stores now, so it is the only path to recovery. The guard does not help with that part, and the service has no delete endpoint, so a wrong event stays where it is.

![After the guard fires the agent gets a diff, the run ends as failed and the wrong event stays in the service](assets/aftermath.svg)

![](assets/divider.svg)

## How to run

```
pip install -r requirements.txt
```

Three steps need no model and finish in seconds:

```
make demo      # the failure and the guard on every API version, one call each
make test      # the test suite
make verify    # score the saved transcripts again and compare with results.json
```

`make demo` is the quickest way to see what the repo is about. `make verify` is the way to check the reported numbers: every transcript under `runs/` holds the task, the guard log and the events the service stored, so the scores can be recomputed without calling a model.

To run the agent yourself you need an OpenAI-compatible endpoint with tool calling:

```
# the default is a local vLLM server
export LLM_BASE_URL=http://localhost:8000/v1
export LLM_MODEL=Qwen/Qwen2.5-7B-Instruct

# a short run into a scratch folder, a few tasks per cell
python -m eval.run --limit 3 --out /tmp/drift-results.json --runs /tmp/drift-runs

# the full run, which replaces results.json, runs/, the chart and the tables below
make reproduce
```

`make reproduce` regenerates the tasks from the fixed seed, runs every API version with and without the guard, saves every transcript under `runs/`, and writes `results.json`, the chart and the tables below. The cell for the old API without the guard runs first. If the requested event is stored in too few of its runs, the run stops, because a model that cannot do the plain task makes the comparison meaningless.

`python -m eval.run --resume` continues an interrupted run. It reuses the transcripts already saved and only calls the model for the missing ones.

To run the service on its own: `CALENDAR_API_VERSION=v2 uvicorn service.app:app`.

![](assets/divider.svg)

## Results

The evaluation runs the same tasks against every API version, each with and without the guard. The figure shows the ten cells and what each one is for.

![The ten cells: a baseline and a no-harm check on the old API, then a silent failure and the guard's answer for each of the four changes](assets/cells.svg)

<!-- results:start -->
| API version | Guard | Tasks | True success | False success | Guard fired | Recovery | Extra tool calls per task |
| --- | --- | --- | --- | --- | --- | --- | --- |
| v1, unchanged | off | 50 | 39 | 11 | 0 | 0 | 1.0 |
| v1, unchanged | on | 50 | 39 | 11 | 0 | 0 | 2.22 |
| v2, field renamed | off | 50 | 0 | 50 | 0 | 0 | 1.12 |
| v2, field renamed | on | 50 | 0 | 0 | 50 | 0 | 1.0 |
| v3, type changed | off | 50 | 0 | 50 | 0 | 0 | 1.16 |
| v3, type changed | on | 50 | 0 | 0 | 50 | 0 | 1.0 |
| v4, default changed | off | 50 | 0 | 50 | 0 | 0 | 1.0 |
| v4, default changed | on | 50 | 0 | 50 | 0 | 0 | 2.22 |
| v5, meaning changed | off | 50 | 0 | 50 | 0 | 0 | 1.0 |
| v5, meaning changed | on | 50 | 0 | 0 | 50 | 0 | 1.0 |

| API version | Guard | Wrong state, guard silent | False alarms | Runs that left a wrong event behind | Runs with a duplicate event |
| --- | --- | --- | --- | --- | --- |
| v1, unchanged | off | n/a | n/a | 0 | 11 |
| v1, unchanged | on | 11 | 0 | 0 | 11 |
| v2, field renamed | off | n/a | n/a | 50 | 0 |
| v2, field renamed | on | 0 | 0 | 50 | 0 |
| v3, type changed | off | n/a | n/a | 50 | 0 |
| v3, type changed | on | 0 | 0 | 50 | 0 |
| v4, default changed | off | n/a | n/a | 50 | 0 |
| v4, default changed | on | 50 | 0 | 50 | 0 |
| v5, meaning changed | off | n/a | n/a | 50 | 0 |
| v5, meaning changed | on | 0 | 0 | 50 | 0 |

Predictions against results:

| API version | Predicted | Guard fired | Prediction |
| --- | --- | --- | --- |
| v1, unchanged | fires in no run | in no run | held |
| v2, field renamed | fires in every run | in every run | held |
| v3, type changed | fires in every run | in every run | held |
| v4, default changed | fires in no run | in no run | held |
| v5, meaning changed | fires in every run | in every run | held |

Checks:

- The model can do the plain task: holds. On v1 without the guard the requested event was stored in 50 of 50 runs, threshold 45.
- Strict success on v1 without the guard, where a duplicate fails the run: 39 of 50.
- v1 with guard does not score lower than v1 without: holds (39 against 39).
- False alarms on the unchanged API: the guard objected to a correct event in no run.

In words:

- v2, field renamed: without the guard, every run ended as done with a wrong calendar. With the guard, no run did. The guard fired in every run, and no run went on to a correct state. A wrong event was left behind in every run.
- v3, type changed: without the guard, every run ended as done with a wrong calendar. With the guard, no run did. The guard fired in every run, and no run went on to a correct state. A wrong event was left behind in every run.
- v4, default changed: without the guard, every run ended as done with a wrong calendar. With the guard, every run did. The guard fired in no run, and no run went on to a correct state. A wrong event was left behind in every run.
- v5, meaning changed: without the guard, every run ended as done with a wrong calendar. With the guard, no run did. The guard fired in every run, and no run went on to a correct state. A wrong event was left behind in every run.
- v1, unchanged: the model created the same event twice in 11 of 50 runs without the guard and 11 of 50 with it, and reported done each time. The guard stayed silent in all of them: each of the two events matches the call that created it, and no postcondition looks at the calendar as a whole.

![False success per API version, guard off against guard on](figures/false_success.png)
<!-- results:end -->

How to read the columns. All of them come from the service store after the run, plus the final status and the guard's log from the run record. No model judges anything.

- True success: the store holds exactly one event that matches the task. Same title, same moment, same set of people, and on `v4` invitations switched on. Two copies of the right event are a wrong calendar and fail the run.
- False success: the agent ended with `done` and the run is not a true success.
- Guard fired: runs in which at least one postcondition failed.
- Recovery: the guard fired during the run and the run still ended as a true success.
- Wrong state, guard silent: the run is not a true success and the guard never fired. These are the misses.
- False alarms: runs in which the guard objected to a stored event that does match the task.
- Extra tool calls per task: agent tool calls plus guard read-backs, minus the single create call the task needs, averaged over the cell.

Two findings sit outside the claim. First, the duplicates on the unchanged API: the model sometimes creates the same event twice and reports done, and the guard cannot see it, because each write is correct on its own. Second, the changed default: the stored event is exactly what the call asked for, and the meeting still does not happen as the user meant it. Both are wrong states that a per-call postcondition written from the arguments does not cover.

The service has no delete endpoint. A run that repairs its call by creating a second event leaves the first, wrong event in the store. Such a run counts as a true success here, and the second table shows how often a wrong event was left behind.

![](assets/divider.svg)

## What this was tested on

<!-- setup:start -->
- Model: `Qwen2.5-7B-Instruct-Q4_K_M-GGUF`
- Tasks: 50, generated from seed 20250314
- Temperature: 0
- Turn limit per run: 8
- Tool schema: written from v1
- API versions:
  - `v1`: none: the API the tool schema was written against
  - `v2`: field rename: attendees -> invitees, unknown fields dropped
  - `v3`: type change: attendees is a list of {email} objects, other entries skipped
  - `v4`: changed default: new optional notify flag, default false (v1 always notified)
  - `v5`: changed meaning: start without an offset is read as UTC, stored in the calendar zone
<!-- setup:end -->

The model was served on CPU by the llama.cpp server through its OpenAI-compatible endpoint, not by vLLM. The service is the mock in `service/`, run in process with a fresh store for every task. The transcripts under `runs/` are the ones the tables were computed from.

![](assets/divider.svg)

## What it was not tested on

- Any real calendar or any real API. There is one mock service.
- Any other kind of drift. There are four changes, one of each kind: a rename, a type change, a changed default and a changed meaning. Enum changes, removed fields, changed status codes and changes to the response are untested, and one example per kind says little about the kind.
- Any other model, any other sampling setting, or repeated runs. Each cell was run once, so there are no error bars.
- Writes that cannot be read back, writes that are slow to become visible, or services where a read costs something.
- Tasks with more than one write, or tasks where the right outcome is not a function of the call arguments.
- Arguments that the service is supposed to change, such as normalised times. The equality checks would fire on those. The detection on `v5` rests on the same equality check, so it cannot tell a shifted meeting from a harmless change of format.
- Cleanup. The guard reports a bad write but does not undo it.
- State across calls. Each postcondition looks at one write, so a duplicate event passes.

The people check finds email addresses by value. That is what lets it survive a rename, and it is also a limit: it would miss a drift that keeps the addresses in the record but changes what they mean.

This is a reproduction for study. It is not production-ready and should not be read as evidence about agents in general.

![](assets/divider.svg)

## Layout

![How the directories of the repo feed into each other](assets/pipeline.svg)

```
service/   mock calendar, five API versions behind CALENDAR_API_VERSION
agent/     tool-calling loop, tool schema frozen at the old API
guard/     postcondition format and the read-after-write check
tasks/     seeded task generator and the generated tasks
eval/      runner for every version with and without the guard, scorer, report, verify
demo.py    the failure and the guard on every API version, no model needed
tests/     service, guard, scorer (with planted wrong states), README rules
runs/      one transcript per task per cell
assets/    README artwork, drawn by assets/build.py
```

## Authorship

The idea, the experiment design and the decisions about what to test and what to report are the author's. An AI coding assistant helped write the code, run the evaluations and edit the text.
