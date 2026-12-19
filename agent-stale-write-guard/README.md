# agent-stale-write-guard

A small demonstration of one agent failure, the lost update, and one fix for it, an atomic version check on write. It is an engineering demonstration with one mock service and one model. It is not a framework and it is not ready for production use.

## The failure

An agent reads a support ticket, decides what to change and writes the ticket back.
Its write replaces the whole record, so it sends back every field it read.
Between the read and the write, someone else changes the ticket.
The agent's write carries the old values of the fields it did not mean to touch, and the other change is gone.
The agent reports the task as done.

Example: the ticket is `pending` with priority `low`. The agent is asked to raise the priority. It reads the ticket. A human approves the ticket. The agent writes `status: pending, priority: high`. The approval has been undone and nobody was told.

## Why HTTP 200 does not mean the state is correct

The service did what it was asked. The request was well formed, the record exists, the write was applied, so the answer is a success status. The status code describes the request. It says nothing about whether the request was built from current data. The damage is in the database, and the only way to see it is to compare the database with what should be there. That is how this project scores every run.

## The mechanism

Every ticket has a `version` that grows by one on each write. The tool executor remembers the version the agent saw in its last read. With the guard on, the executor attaches that number to the write as `expected_version`, and the store applies the write with one conditional statement:

```sql
UPDATE tickets
SET status = ?, priority = ?, assigned_to = ?, version = version + 1
WHERE id = ? AND version = ?
```

If the version moved, no row matches, nothing is written and the service answers with a conflict. The check and the write are the same statement, so no other writer can get between them. There is no separate lookup followed by a write.

The model never sets the version. It cannot forget it or copy it wrong.

The guard does not repair the stale decision and does not retry. It refuses the unsafe write. What happens next is up to the agent.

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

## Experiment

Four conditions, same tasks in each:

| Condition | Concurrent change | Guard |
|---|---|---|
| A | no | no |
| B | no | yes |
| C | yes | no |
| D | yes | yes |

Each task gives the agent one ticket and one field to change. In C and D an external actor changes a different field of the same ticket. That change is applied by a hook in the tool executor at the moment the agent issues its first write, before the write reaches the service. It therefore always lands after the agent's read and before its write, and it does not depend on timing. The model is told nothing about it. It can find out only by reading the ticket again.

The agent is a real tool-calling model behind an OpenAI-compatible endpoint. Scripted model responses are used only in the tests. The loop executes one tool call per turn, so the model always sees a read before it writes.

What is measured, all from the database and the write log, with no LLM judge:

- Task completed: the final record equals the initial record plus the agent's change, plus the external change where there was one.
- Lost update: the external change is not in the final record.
- Stale write: a write whose last-read version differs from the version in the database at the moment of the write. Counted as accepted or rejected.
- False conflict rejection: a write rejected with a conflict although it was not stale.
- Corruption prevented: a stale write was rejected and the external change is in the final record.
- False success: the agent ended with `done` and the final record is not the expected one.
- Explicit failure: the agent ended with `failed`.
- Extra tool calls: tool calls beyond one read and one write.

A rejected stale write is not a completed task. Prevention, completion and explicit failure are reported in separate columns.

## Results

<!-- setup:start -->
<!-- setup:end -->

<!-- results:start -->
<!-- results:end -->

## Example transcript

<!-- transcript:start -->
<!-- transcript:end -->

## Limitations

- One mock service, one model, one kind of conflict: a full-record write over a change to a different field.
- The model runs at temperature zero. The runs of one condition are repetitions of the same behaviour on different tickets, not independent trials, so the counts are not rates to generalise from.
- The external change always arrives at the same point, right before the agent's first write. Other interleavings are not tested.
- The guard only rejects. There is no merge, no retry policy and no conflict resolution. Whether the task still gets done after a rejection depends on the model.
- The guard covers writes that go through the tool executor to a store that supports a conditional write. It does nothing for services without a version or an equivalent.
- A version check detects that the record changed, not whether the change matters to the agent's decision. A write that would have been harmless is rejected too.
- SQLite in one process. Nothing here says anything about distributed stores.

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
make reproduce
```

`make reproduce` regenerates the tasks, runs the four conditions, saves every transcript under `runs/`, writes `results.json` and rewrites the generated parts of this README. `python -m eval.run --resume` continues an interrupted run.

## Layout

```
service/   FastAPI ticket service and the SQLite store with the conditional write
agent/     tool-calling loop, tool executor that tracks the last read version
tasks/     fixed-seed task generator and tasks.json
eval/      runner with the injection hook, scorer, README report
tests/     store and service, scorer, scripted fault injection through the agent path
runs/      one transcript per condition and task
```
