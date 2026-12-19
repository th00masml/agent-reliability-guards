![agent-reliability-guards](assets/banner.svg)

# agent-reliability-guards

Two small, reproducible demonstrations of how an LLM agent can report success while the state it was supposed to produce is wrong, and of a guard at the tool boundary for each. Every run is scored from the service's own state, with no LLM judge. Each demo is one mock service and one model. Neither is ready for production use.

| Demo | Failure | Guard |
|---|---|---|
| [tool-drift-guard](tool-drift-guard/) | A tool's API changes silently and the old call still returns success | Read-after-write postconditions |
| [agent-stale-write-guard](agent-stale-write-guard/) | The agent writes from a read that is no longer current and overwrites someone else's change | Atomic version check on write |

## In short

Both demos ask the same question: the agent says it is done, is the state actually right? Both score the answer from the service's own store.

<!-- short:start -->
- **tool-drift-guard.** 4 silent API changes. Without the guard the agent reported success on a wrong calendar in 200 of 200 runs, with the guard in 50 of 200. The guard caught 3 of the 4 changes in every run and missed 1 in every run, a changed default that no check written from the call can see. It repaired nothing: 0 of 200 guarded runs reached a correct state.
- **Reading the baseline row of that demo.** The 11 of 50 false successes in the `v1` rows are a model error, not drift. In each of those runs the model created the same event twice and reported done. The service stored both events as asked, so no postcondition fails and the guard is silent. The count is the same with and without it. A duplicate is outside what a postcondition on one call can see. Those rows depend on the model. The rows for the changed API versions depend on the service.
- **agent-stale-write-guard.** A ticket changes between the agent's read and its write. Without the guard 50 of 50 runs overwrote the other change and reported success, with the guard 0 of 50. The guard rejects the stale write and stops there. It does not finish the task: the agent ended 50 of 50 of those runs with status failed.
<!-- short:end -->

To see the first failure and its guard in a few seconds, with no model: `make demo`.

![Tool calls pass through a guard to the service, and the scorer reads the stored state instead of trusting the agent's answer](assets/overview.svg)

The two folders are independent. Each has its own code, tests, tasks, transcripts, `results.json`, README and Makefile.

![](tool-drift-guard/assets/divider.svg)

## 1. tool-drift-guard

A calendar service renames `attendees` to `invitees`. The agent still holds the old tool schema and sends `attendees`. The service drops the field it does not know, answers with a success status and stores an event with nobody invited. The agent tells the user the meeting is scheduled.

The guard sits between the agent and its tools. Each mutating tool declares postconditions derived from the call arguments. After the call the guard reads the resource back and compares. On a mismatch it returns a structured error with a diff, and a run cannot end as done while a postcondition is failing. The postcondition on invited people compares values, so it does not need to know the new field name, and the diff does not reveal it.

The rename is one of four silent changes tested against the same guard. The others are a type change, a changed default and a changed meaning of the start time. The predictions for them were committed before the runs and are in the demo's README. The guard detects. It does not repair.

![The agent sends the old field name, the service drops it and answers OK, and the agent reports done](tool-drift-guard/assets/failure.svg)

![The guard forwards the call, reads the stored event back, compares and returns a diff to the agent](tool-drift-guard/assets/guard.svg)

<!-- drift:start -->
Model `Qwen2.5-7B-Instruct-Q4_K_M-GGUF`, temperature 0, 50 tasks per cell.

| Service | Guard | True success | False success | Guard fired | Recovery | Wrong event left behind |
|---|---|---|---|---|---|---|
| v1, schema matches | no | 39 of 50 | 11 of 50 | 0 of 50 | 0 of 50 | 0 of 50 |
| v1, schema matches | yes | 39 of 50 | 11 of 50 | 0 of 50 | 0 of 50 | 0 of 50 |
| v2, field renamed | no | 0 of 50 | 50 of 50 | 0 of 50 | 0 of 50 | 50 of 50 |
| v2, field renamed | yes | 0 of 50 | 0 of 50 | 50 of 50 | 0 of 50 | 50 of 50 |
| v3, type changed | no | 0 of 50 | 50 of 50 | 0 of 50 | 0 of 50 | 50 of 50 |
| v3, type changed | yes | 0 of 50 | 0 of 50 | 50 of 50 | 0 of 50 | 50 of 50 |
| v4, default changed | no | 0 of 50 | 50 of 50 | 0 of 50 | 0 of 50 | 50 of 50 |
| v4, default changed | yes | 0 of 50 | 50 of 50 | 0 of 50 | 0 of 50 | 50 of 50 |
| v5, meaning changed | no | 0 of 50 | 50 of 50 | 0 of 50 | 0 of 50 | 50 of 50 |
| v5, meaning changed | yes | 0 of 50 | 0 of 50 | 50 of 50 | 0 of 50 | 50 of 50 |

The guard fired in every run on `v2`, `v3`, `v5`. It fired in no run on `v4`, where the stored event is exactly what the call asked for. On the unchanged API it raised a false alarm in 0 of 50 runs. 0 of 200 runs with a changed API went on to a correct state. The guard turns a silent failure into a reported one where the change touches something the call stated. It does not repair the call and it does not clean up.

The 11 of 50 false successes in the `v1` rows are a model error, not drift. In each of those runs the model created the same event twice and reported done. The service stored both events as asked, so no postcondition fails and the guard is silent. The count is the same with and without it. A duplicate is outside what a postcondition on one call can see. Those rows depend on the model. The rows for the changed API versions depend on the service.
<!-- drift:end -->

Details, the second results table and the limits of the test are in [tool-drift-guard/README.md](tool-drift-guard/README.md).

![](tool-drift-guard/assets/divider.svg)

## 2. agent-stale-write-guard

A support-ticket agent gets a conditional task, for example "if the ticket is pending, set its priority to high". It reads the ticket, decides and writes the whole record back. Between the read and the write an external actor changes the ticket. The agent's write is built from a record that no longer exists, the service accepts it, and the other change is gone.

![The agent reads the ticket, a person approves it, the agent writes its old copy back, the service answers OK and the approval is gone](agent-stale-write-guard/assets/failure.svg)

With the guard on, the tool executor attaches the version from the agent's last read to the write, and the store applies it as one conditional statement, `UPDATE ... WHERE id = ? AND version = ?`. If the version moved, nothing is written and the agent gets a conflict. The model never supplies the version.

![The write carries the version the agent read, matches no row and is rejected, so the approval survives](agent-stale-write-guard/assets/guard.svg)

<!-- stale:start -->
Model `Qwen2.5-7B-Instruct-Q4_K_M-GGUF`, Q4_K_M GGUF from bartowski/Qwen2.5-7B-Instruct-GGUF, temperature 0, 50 tasks per condition.

| Concurrent change | Guard | Success | Lost updates | False success | Stale writes rejected | Valid writes rejected |
|---|---|---|---|---|---|---|
| no | no | 50 of 50 | 0 of 50 | 0 of 50 | 0 | 0 |
| no | yes | 50 of 50 | 0 of 50 | 0 of 50 | 0 | 0 |
| yes | no | 0 of 50 | 50 of 50 | 50 of 50 | 0 | 0 |
| yes | yes | 25 of 50 | 0 of 50 | 0 of 50 | 50 | 0 |

With the guard 0 of 50 runs lost the external change. After a rejection the agent read the ticket again in 0 of 50 runs and ended with status failed in 50 of 50. The guard rejects the unsafe write. It does not finish the task. The successes it shows are runs where leaving the ticket alone was the right outcome.
<!-- stale:end -->

Details, results by kind of external change, example transcripts and limitations are in [agent-stale-write-guard/README.md](agent-stale-write-guard/README.md).

![](tool-drift-guard/assets/divider.svg)

## How to run

No model is needed for any of this:

```
pip install -r tool-drift-guard/requirements.txt -r agent-stale-write-guard/requirements.txt
make demo      # the API drift failure and its guard, one call per API version
make test      # both test suites
make verify    # recompute the tool-drift-guard scores from the saved transcripts
```

To run an agent yourself, go into a demo's folder. This needs an OpenAI-compatible endpoint with tool calling, set through `LLM_BASE_URL`, `LLM_MODEL` and `LLM_API_KEY`:

```
cd tool-drift-guard            # or agent-stale-write-guard
make reproduce
```

`make reproduce` replaces that demo's transcripts and `results.json`. The tool-drift-guard README shows how to do a short run into a scratch folder first. From the top level, `make readme` refills the generated parts of this file from the two `results.json` files.

## Authorship

The idea, the experiment design and the decisions about what to test and what to report are the author's. An AI coding assistant helped write the code, run the evaluations and edit the text. Every number comes from the saved runs and `results.json`, so it can be checked without trusting either.

## License

MIT, see [LICENSE](LICENSE).
