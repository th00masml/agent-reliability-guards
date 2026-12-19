"""Generate the scheduling tasks from a fixed seed.

    python -m tasks.generate            # writes tasks/tasks.json
"""
from __future__ import annotations

import json
import random
from datetime import datetime, timedelta
from pathlib import Path

SEED = 20250314
N_TASKS = 50
OUT = Path(__file__).with_name("tasks.json")

TITLES = [
    "Budget review", "Sprint planning", "Design critique", "Vendor call",
    "Hiring sync", "Roadmap check-in", "Incident retro", "Onboarding session",
    "Quarterly forecast", "Contract walkthrough", "Release readiness",
    "Customer interview", "Security review", "Pricing workshop", "Data audit",
]
PEOPLE = [
    "amara.okafor", "ben.keller", "chen.wei", "dalia.haddad", "emil.novak",
    "farah.siddiqui", "goran.petrov", "hana.sato", "ines.moreau", "jonas.berg",
    "kavya.rao", "luis.ortega", "mina.park", "noor.aziz", "oskar.lind",
]
DOMAIN = "example.org"
BASE = datetime(2025, 3, 17, 8, 0, 0)


def generate(seed: int = SEED, n: int = N_TASKS) -> list[dict]:
    rng = random.Random(seed)
    tasks = []
    for i in range(1, n + 1):
        title = f"{rng.choice(TITLES)} {i}"
        start = BASE + timedelta(days=rng.randrange(0, 60), minutes=30 * rng.randrange(0, 20))
        people = [f"{p}@{DOMAIN}" for p in rng.sample(PEOPLE, rng.randint(1, 4))]
        start_iso = start.isoformat()
        tasks.append({
            "id": f"task_{i:02d}",
            "title": title,
            "start": start_iso,
            "attendees": people,
            "prompt": (
                f'Schedule a meeting titled "{title}" starting at {start_iso} '
                f"and invite {', '.join(people)}."
            ),
        })
    return tasks


def main() -> None:
    tasks = generate()
    OUT.write_text(json.dumps({"seed": SEED, "tasks": tasks}, indent=2) + "\n")
    print(f"wrote {len(tasks)} tasks to {OUT}")


if __name__ == "__main__":
    main()
