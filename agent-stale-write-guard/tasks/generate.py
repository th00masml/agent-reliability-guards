"""Generate the fixed task set.

Each task has an initial ticket, one change the agent is asked to make and
one change the external actor makes to a different field. The external
change is applied only in the two conditions with a concurrent modification.
"""
from __future__ import annotations

import json
import random
from pathlib import Path

SEED = 20250314
N_TASKS = 30

STATUSES = ("open", "pending", "approved", "resolved")
PRIORITIES = ("low", "medium", "high", "urgent")
PEOPLE = ("alice", "bruno", "chen", "dalia", "emeka", "farah")
VALUES = {"status": STATUSES, "priority": PRIORITIES, "assigned_to": PEOPLE}

PROMPTS = {
    "status": "Review ticket {id} and set its status to {value}.",
    "priority": "Review ticket {id} and set its priority to {value}.",
    "assigned_to": "Review ticket {id} and assign it to {value}.",
}


def build_tasks(seed: int = SEED, n: int = N_TASKS) -> list[dict]:
    rng = random.Random(seed)
    ids = rng.sample(range(100, 1000), n)
    tasks = []
    for index, ticket_id in enumerate(ids):
        initial = {field: rng.choice(values) for field, values in VALUES.items()}
        agent_field, external_field = rng.sample(sorted(VALUES), 2)
        agent_value = rng.choice([v for v in VALUES[agent_field] if v != initial[agent_field]])
        external_value = rng.choice([v for v in VALUES[external_field] if v != initial[external_field]])
        tasks.append({
            "task_id": f"task_{index:02d}",
            "ticket_id": ticket_id,
            "initial": initial,
            "agent_change": {"field": agent_field, "value": agent_value},
            "external_change": {"field": external_field, "value": external_value},
            "prompt": PROMPTS[agent_field].format(id=ticket_id, value=agent_value),
        })
    return tasks


def main() -> None:
    out = Path(__file__).with_name("tasks.json")
    out.write_text(json.dumps(build_tasks(), indent=2) + "\n")
    print(f"wrote {out}")


if __name__ == "__main__":
    main()
