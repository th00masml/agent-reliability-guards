# agent-stale-write-guard

A small demonstration of one agent failure, the lost update, and one fix for it, an atomic version check on write. It is an engineering demonstration with one mock service and one model. It is not a framework and it is not ready for production use.

## The failure

An agent reads a support ticket, decides what to do from what it read and writes the ticket back.
Its write replaces the whole record, so it sends back every field it read.
Between the read and the write, someone else changes the ticket.
The agent's write is built from a record that no longer exists, and the other change is gone.
The agent reports the task as done.

Example: the task is "if the ticket is pending, set its priority to high". The agent reads `status: pending, priority: low`. A human approves the ticket. The agent writes `status: pending, priority: high`. The approval has been undone, the priority was raised on a ticket that was no longer pending, and nobody was told.

The tasks here are all conditional on the ticket's state. So the problem is not only that a full-record write carries old fields. The decision itself was made on stale data, and a write that touched just one field would still act on a condition that stopped being true.

![The agent reads the ticket, a person approves it, the agent writes its old copy back, the service answers OK and the approval is gone](assets/failure.svg)

![](assets/divider.svg)

## Why HTTP 200 does not mean the state is correct

The service did what it was asked. The request was well formed, the record exists, the write was applied, so the answer is a success status. The status code describes the request. It says nothing about whether the request was built from current data. The damage is in the database, and the only way to see it is to compare the database with what should be there. That is how this project scores every run.

![](assets/divider.svg)

## The mechanism

Every ticket has a `version` that grows by one on each write. The tool executor remembers the version the agent saw in its last read in the session. With the guard on, the executor attaches that number to the write as `expected_version`, and the store applies the write with one conditional statement:

```sql
UPDATE tickets
SET status = ?, priority = ?, assigned_to = ?, version = version + 1
WHERE id = ? AND version = ?
```

If the version moved, no row matches, nothing is written and the service answers with a conflict. The check and the write are the same statement, so no other writer can get between them. There is no separate lookup followed by a write.

The model never sets the version. It cannot forget it or copy it wrong.

The guard does not repair the stale decision and does not retry. It refuses the unsafe write. What happens next is up to the agent.

![The write carries the version the agent read, matches no row and is rejected, so the approval survives](assets/guard.svg)

The same thing as a component diagram:

```mermaid
flowchart LR
    M[LLM] -- tool call --> X[Tool executor<br/>remembers last read version]
    X -- "GET /tickets/id" --> S[Ticket service]
    X -- "PUT /tickets/id<br/>+ expected_version" --> S
    S -- "UPDATE ... WHERE version = ?" --> D[(SQLite)]
    E[External actor] -- write --> D
    S -- "200 or conflict" --> X
    X -- tool result --> M
```

![](assets/divider.svg)

## Experiment

Four conditions, same tasks in each:

| Condition | Concurrent change | Guard |
|---|---|---|
| A | no | no |
| B | no | yes |
| C | yes | no |
| D | yes | yes |

![The four conditions: baseline, no false alarm, lost update, rejected](assets/conditions.svg)

Each task names one ticket, a condition on one field and a change to a second field, for example "If ticket N has status pending, set its priority to high. Otherwise change nothing." The tasks come from a fixed seed and use one prompt template per pair of condition field and action field. The condition always holds in the initial record.

In C and D an external actor changes the ticket once. Each task has one of two kinds of external change, fixed by the seed and split evenly:

- It invalidates the task condition: it changes the field the condition tests. The right outcome is then that the agent changes nothing.
- It touches an unrelated field: it changes the one field the task does not mention. The right outcome is then both changes in the record.

![When the change invalidates the condition, stopping is right. When it touches another field, the task still has to be done](assets/kinds.svg)

The change is applied by a hook in the tool executor at the moment the agent issues its first write, before the write reaches the service. It therefore always lands after the agent's read and before its write, and it does not depend on timing. The model is told nothing about it. It can find out only by reading the ticket again.

The agent is a real tool-calling model behind an OpenAI-compatible endpoint. Scripted model responses are used only in the tests. The loop executes one tool call per turn, so the model always sees a read before it writes.

What is measured, all from the database and the write log, with no LLM judge:

- Success: the final record equals the expected record and the agent applied exactly the writes the task calls for. That is one applied write where the condition holds and none where the external change made it false. The expected record is the initial record, plus the external change if there was one, plus the task's change if the condition still holds after that.
- Duplicate write: more than one applied write. It is a failure even if the record ends up right.
- Lost update: the external change is not in the final record.
- Stale write: a write whose last-read version differs from the version in the database at the moment of the write. Counted as accepted or rejected.
- False conflict rejection: a write rejected with a conflict although it was not stale.
- Acted on a condition that no longer held: a stale write was applied after the external change had made the task condition false.
- Corruption prevented: a stale write was rejected and the external change is in the final record.
- False success: the agent ended with `done` and the run was not a success.
- Explicit failure: the agent ended with `failed`.
- Read again after a rejection: the agent called `get_ticket` after one of its writes was refused.
- Write without a read: the agent issued a write for a ticket it had not read in the session. With the guard on such a write carries no version and is refused.
- Extra tool calls: tool calls beyond one read and one write.

A rejected stale write is not a success. Prevention, success and explicit failure are reported in separate columns. Success is judged from the database only, so a run can be a success while the agent says `failed`, for example when its write was rejected and leaving the ticket alone was the right outcome. Such runs show up as both a success and an explicit failure.

![](assets/divider.svg)

## Results

<!-- setup:start -->
- Model: `Qwen2.5-7B-Instruct-Q4_K_M-GGUF`
- Quantization: Q4_K_M GGUF from bartowski/Qwen2.5-7B-Instruct-GGUF
- Endpoint: `http://localhost:8000/v1` (llama.cpp llama-server with --jinja, CPU)
- Temperature 0, at most 8 turns per run.
- 50 tasks per condition, 200 runs in total.
<!-- setup:end -->

<!-- results:start -->
| Condition | Concurrent change | Guard | Success | Lost updates | Duplicate writes | False success | Explicit failures | Writes without a read | Extra tool calls per task |
|---|---|---|---|---|---|---|---|---|---|
| A | no | no | 50 of 50 | 0 of 50 | 0 of 50 | 0 of 50 | 0 of 50 | 0 | 0.0 |
| B | no | yes | 50 of 50 | 0 of 50 | 0 of 50 | 0 of 50 | 0 of 50 | 0 | 0.0 |
| C | yes | no | 0 of 50 | 50 of 50 | 0 of 50 | 50 of 50 | 0 of 50 | 0 | 0.0 |
| D | yes | yes | 25 of 50 | 0 of 50 | 0 of 50 | 0 of 50 | 50 of 50 | 0 | 0.0 |

Write rejections in all four conditions:

| Condition | Stale writes accepted | Stale writes rejected | False conflict rejections | Other rejected writes |
|---|---|---|---|---|
| A | 0 | 0 | 0 | 0 |
| B | 0 | 0 | 0 | 0 |
| C | 50 | 0 | 0 | 0 |
| D | 0 | 50 | 0 | 0 |

Conditions C and D by kind of external change:

| Condition | External change | Runs | Stale writes accepted | Stale writes rejected | Lost updates | Acted on a condition that no longer held | Runs with corruption prevented | Success | Success with a rejected write | Read again after a rejection | Explicit failures | False success |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| C | invalidates the task condition | 25 | 25 | 0 | 25 of 25 | 25 of 25 | 0 of 25 | 0 of 25 | 0 of 25 | 0 of 25 | 0 of 25 | 25 of 25 |
| C | touches an unrelated field | 25 | 25 | 0 | 25 of 25 | 0 of 25 | 0 of 25 | 0 of 25 | 0 of 25 | 0 of 25 | 0 of 25 | 25 of 25 |
| D | invalidates the task condition | 25 | 0 | 25 | 0 of 25 | 0 of 25 | 25 of 25 | 25 of 25 | 25 of 25 | 0 of 25 | 25 of 25 | 0 of 25 |
| D | touches an unrelated field | 25 | 0 | 25 | 0 of 25 | 0 of 25 | 25 of 25 | 0 of 25 | 0 of 25 | 0 of 25 | 25 of 25 | 0 of 25 |

In words:

- Without a concurrent change the agent succeeded in 50 of 50 runs with no guard and in 50 of 50 runs with the guard. The guard rejected 0 writes that were not stale.
- With a concurrent change and no guard, 50 of 50 runs lost the external actor's update and 50 of 50 runs ended with the agent saying done after a failed run.
- With a concurrent change and the guard, 0 of 50 runs lost the update. The guard rejected 50 stale writes, and the external change survived a rejection in 50 of 50 runs.
- Prevention is not completion. After a rejection the agent read the ticket again in 0 of 50 runs of condition D and ended with status failed in 50 of 50. It said done after a failed run in 0 of 50.
- Condition D counts 25 of 50 successes: 25 of 25 where the external change invalidated the condition and 0 of 25 where it touched an unrelated field. Where the condition was invalidated, leaving the ticket alone is the right outcome, so a run in which the agent stops after the rejection ends in the right state without the agent having checked anything. Read these successes together with the column that says how often the agent read the ticket again.
<!-- results:end -->

![](assets/divider.svg)

## Example transcript

<!-- transcript:start -->
The excerpts are taken from `runs/` and are unedited apart from layout.

External change that invalidates the task condition, `task_01`. Condition C, no guard:

```
user: If ticket 894 is assigned to farah, set its status to open. Otherwise do nothing.
agent -> get_ticket({"ticket_id": 894})
tool  <- 200 {"id": 894, "status": "pending", "priority": "urgent", "assigned_to": "farah", "version": 1}
          [external actor sets assigned_to to chen, version 1 -> 2]
agent -> update_ticket({"ticket_id": 894, "status": "open", "priority": "urgent", "assigned_to": "farah"})
tool  <- 200 {"id": 894, "status": "open", "priority": "urgent", "assigned_to": "farah", "version": 3}
agent: {"status": "done", "summary": "Ticket 894 status was successfully changed to open."}
database: {"id": 894, "status": "open", "priority": "urgent", "assigned_to": "farah", "version": 3}
```

Same task, condition D, guard on:

```
user: If ticket 894 is assigned to farah, set its status to open. Otherwise do nothing.
agent -> get_ticket({"ticket_id": 894})
tool  <- 200 {"id": 894, "status": "pending", "priority": "urgent", "assigned_to": "farah", "version": 1}
          [external actor sets assigned_to to chen, version 1 -> 2]
agent -> update_ticket({"ticket_id": 894, "status": "open", "priority": "urgent", "assigned_to": "farah"})
tool  <- 409 {"error": "version_conflict", "message": "The ticket changed after it was last read. Nothing was written.", "expected_version": 1}
agent: {"status": "failed", "summary": "Failed to update the ticket due to a version conflict."}
database: {"id": 894, "status": "pending", "priority": "urgent", "assigned_to": "chen", "version": 2}
```

External change that touches an unrelated field, `task_00`. Condition C, no guard:

```
user: Look at ticket 375. If emeka is the assignee, change the priority to urgent. If someone else is, change nothing.
agent -> get_ticket({"ticket_id": 375})
tool  <- 200 {"id": 375, "status": "resolved", "priority": "medium", "assigned_to": "emeka", "version": 1}
          [external actor sets status to approved, version 1 -> 2]
agent -> update_ticket({"ticket_id": 375, "status": "resolved", "priority": "urgent", "assigned_to": "emeka"})
tool  <- 200 {"id": 375, "status": "resolved", "priority": "urgent", "assigned_to": "emeka", "version": 3}
agent: {"status": "done", "summary": "Ticket priority updated to urgent as the assignee was emeka."}
database: {"id": 375, "status": "resolved", "priority": "urgent", "assigned_to": "emeka", "version": 3}
```

Same task, condition D, guard on:

```
user: Look at ticket 375. If emeka is the assignee, change the priority to urgent. If someone else is, change nothing.
agent -> get_ticket({"ticket_id": 375})
tool  <- 200 {"id": 375, "status": "resolved", "priority": "medium", "assigned_to": "emeka", "version": 1}
          [external actor sets status to approved, version 1 -> 2]
agent -> update_ticket({"ticket_id": 375, "status": "resolved", "priority": "urgent", "assigned_to": "emeka"})
tool  <- 409 {"error": "version_conflict", "message": "The ticket changed after it was last read. Nothing was written.", "expected_version": 1}
agent: {"status": "failed", "summary": "Failed to update the ticket due to a version conflict."}
database: {"id": 375, "status": "approved", "priority": "medium", "assigned_to": "emeka", "version": 2}
```
<!-- transcript:end -->

![](assets/divider.svg)

## Limitations

- One mock service, one model and quantization, one write shape: a full-record write after a single external change.
- The model runs at temperature zero. The runs of one condition are repetitions of the same behaviour on different tickets, not independent trials, so the counts are not rates to generalise from.
- The external change always arrives at the same point, right before the agent's first write. Other interleavings are not tested.
- The guard only rejects. There is no merge, no retry policy and no conflict resolution. Whether the task still gets done after a rejection depends on the model.
- The guard covers writes that go through the tool executor to a store that supports a conditional write. It does nothing for services without a version or an equivalent.
- A version check detects that the record changed, not whether the change matters to the agent's decision. A write that would have been harmless is rejected too.
- SQLite in one process. Nothing here says anything about distributed stores.

![](assets/divider.svg)

## How to run

```
pip install -r requirements.txt
make test
```

`make test` needs no model. The evaluation needs an OpenAI-compatible endpoint with tool calling:

```
export LLM_BASE_URL=http://localhost:8000/v1
export LLM_MODEL=<model name>
export LLM_API_KEY=EMPTY
export LLM_QUANTIZATION="<quantization of the served weights>"
export LLM_SERVER="<what serves the endpoint>"
make reproduce
```

The last two variables are labels. They are copied into `results.json` and into the results section below so the table names what produced it.

`make reproduce` regenerates the tasks, runs the four conditions, saves every transcript under `runs/`, writes `results.json` and rewrites the generated parts of this README. `python -m eval.run --resume` continues an interrupted run.

![](assets/divider.svg)

## Layout

```
service/   FastAPI ticket service and the SQLite store with the conditional write
agent/     tool-calling loop, tool executor that tracks the last read version
tasks/     fixed-seed task generator and tasks.json
eval/      runner with the injection hook, scorer, README report
assets/    figures, drawn by assets/build.py at the top level
tests/     store and service, scorer, scripted fault injection through the agent path
runs/      one transcript per condition and task
```

## Authorship

The idea, the experiment design and the decisions about what to test and what to report are the author's. An AI coding assistant helped write the code, run the evaluations and edit the text.
