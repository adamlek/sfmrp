from pathlib import Path

from sfmrp.pipeline import save_jsonl

WORKLOADS = {
    "cheap": "reading * 2",
    "cpu": "sum((reading + offset * 7) % 97 for offset in range(250))",
}


def write_input(path: Path, rows: int) -> None:
    save_jsonl(
        (
            {
                "id": number,
                "active": number % 5 != 0,
                "reading": number % 101,
                "device": {"id": number % 64, "site": "north" if number % 2 else "south"},
                "samples": [number % 101, (number + 1) % 101],
            }
            for number in range(1, rows + 1)
        ),
        path,
    )


def write_pipeline(path: Path, expression: str) -> None:
    path.write_text(f"""\
input: rows.jsonl
steps:
  - filter:
      where: active is True
  - map:
      apply: "{expression}"
      into: score
  - write: [id, score]
""")
