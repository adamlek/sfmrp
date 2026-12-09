import argparse
import json
from pathlib import Path
from random import Random


def sensor_record(random: Random) -> dict[str, object]:
    return {
        "sensor": f"s-{random.randrange(100):02d}",
        "active": random.random() < 0.8,
        "battery": random.randint(0, 100),
        "readings": [round(random.uniform(-10, 40), 1) for _ in range(random.randint(1, 5))],
        "location": {
            "lat": round(random.uniform(55, 69), 4),
            "lon": round(random.uniform(11, 24), 4),
        },
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate random sensor records as JSONL.")
    parser.add_argument("count", type=int, help="number of records to generate")
    parser.add_argument("output", type=Path, help="destination JSONL file")
    parser.add_argument("--seed", type=int, help="seed for repeatable output")
    args = parser.parse_args()
    if args.count < 0:
        parser.error("count must be non-negative")

    random = Random(args.seed)
    with args.output.open("w", encoding="utf-8", newline="\n") as output:
        for _ in range(args.count):
            output.write(json.dumps(sensor_record(random), separators=(",", ":")) + "\n")


if __name__ == "__main__":
    main()
