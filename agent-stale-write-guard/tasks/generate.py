"""Generate the fixed task set.

Every task is conditional on the ticket's state: "if <field> is <value>,
change <other field>, otherwise change nothing". The condition holds in the
initial record, so without interference the right outcome is one write.

Each task also carries one external change, applied only in the two
conditions with a concurrent modification. It is one of two kinds:

  invalidates_condition  changes the field the task condition tests
  unrelated_field        changes the one field the task does not mention
"""
from __future__ import annotations

import json
import random
from pathlib import Path

SEED = 20250314
N_TASKS = 50

STATUSES = ("open", "pending", "approved", "resolved")
PRIORITIES = ("low", "medium", "high", "urgent")
PEOPLE = ("alice", "bruno", "chen", "dalia", "emeka", "farah")
VALUES = {"status": STATUSES, "priority": PRIORITIES, "assigned_to": PEOPLE}
KINDS = ("invalidates_condition", "unrelated_field")

# One template per (condition field, action field) pair.
TEMPLATES = {
    ("status", "priority"):
        "If ticket {id} has status {c}, set its priority to {a}. Otherwise change nothing.",
    ("status", "assigned_to"):
        "Ticket {id}: when the status is {c}, assign it to {a}. If the status is anything else, leave the ticket alone.",
    ("priority", "status"):
        "Check ticket {id}. If its priority is {c}, set the status to {a}. If it is not, do not modify the ticket.",
    ("priority", "assigned_to"):
        "If ticket {id} has {c} priority, hand it over to {a}. Otherwise leave it as it is.",
    ("assigned_to", "status"):
        "If ticket {id} is assigned to {c}, set its status to {a}. Otherwise do nothing.",
    ("assigned_to", "priority"):
        "Look at ticket {id}. If {c} is the assignee, change the priority to {a}. If someone else is, change nothing.",
}


def build_tasks(seed: int = SEED, n: int = N_TASKS) -> list[dict]:
    rng = random.Random(seed)
    ids = rng.sample(range(100, 1000), n)
    pairs = sorted(TEMPLATES)
    kinds = [KINDS[i % 2] for i in range(n)]
    rng.shuffle(kinds)
    tasks = []
    for index, ticket_id in enumerate(ids):
        condition_field, action_field = pairs[index % len(pairs)]
        (unrelated_field,) = set(VALUES) - {condition_field, action_field}
        initial = {field: rng.choice(values) for field, values in VALUES.items()}
        action_value = rng.choice([v for v in VALUES[action_field] if v != initial[action_field]])
        kind = kinds[index]
        external_field = condition_field if kind == "invalidates_condition" else unrelated_field
        external_value = rng.choice([v for v in VALUES[external_field] if v != initial[external_field]])
        tasks.append({
            "task_id": f"task_{index:02d}",
            "ticket_id": ticket_id,
            "template": f"{condition_field}->{action_field}",
            "initial": initial,
            "condition": {"field": condition_field, "value": initial[condition_field]},
            "action": {"field": action_field, "value": action_value},
            "external_change": {"kind": kind, "field": external_field, "value": external_value},
            "prompt": TEMPLATES[(condition_field, action_field)].format(
                id=ticket_id, c=initial[condition_field], a=action_value),
        })
    return tasks


def main() -> None:
    out = Path(__file__).with_name("tasks.json")
    out.write_text(json.dumps(build_tasks(), indent=2) + "\n")
    print(f"wrote {out}")


if __name__ == "__main__":
    main()
