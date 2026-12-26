"""Eval: the agent on the real model, graded on what it did (tool calls and the data it left).

Each case starts from a fresh database with one user, Ana, who logged two trips (Barcelona 5 stars,
Rome 3 stars). A case passes when the calls it expects were made, the ones it forbids were not,
the arguments match, and the trips left in the database are what the case says.

Run by hand, never in pytest: every run costs requests and the model's answers vary.
    uv run python evals/eval_agent.py            # 2 runs of every case
    uv run python evals/eval_agent.py --runs 3
Each set is appended to evals/agent_results.md with its date and model.
"""

import argparse
import datetime
import json
import uuid
import tempfile
from pathlib import Path
from typing import Any

from destiny import agent, config, llm, store, tools, tracing

HERE = Path(__file__).parent
CASES = HERE / "agent_cases.jsonl"
RESULTS = HERE / "agent_results.md"


def fresh_user(folder: Path) -> int:
    config.DB_FILE = folder / f"eval-{uuid.uuid4().hex}.db"  # a new file every run: Windows can't delete a file that i still open
    store.init_db()
    user_id, _ = store.create_user("ana", "secret123")
    assert user_id is not None
    store.add_trip(user_id, "barcelona", 5, "Best tapas of my life.", "2026-03-10", "2026-03-14", 420.0)
    store.add_trip(user_id, "rome", 3, "Crowded.", "2026-06-02", "2026-06-06", 610.0)
    return user_id


def matches(expected: dict[str, Any], given: dict[str, Any]) -> bool:
    for key, value in expected.items():
        got = given.get(key)
        if isinstance(value, list):
            if not set(value) <= set(got or []):
                return False
        elif isinstance(value, str) and isinstance(got, str):
            if value.lower() != got.lower():
                return False
        elif value != got:
            return False
    return True


def run_case(case: dict[str, Any], folder: Path) -> list[str]:
    """One run of one case. Returns what went wrong; an empty list is a pass."""
    user_id = fresh_user(folder)
    answer = case.get("answer", False)
    calls: list[tuple[str, dict[str, Any]]] = []

    def run_tool(name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        calls.append((name, arguments))
        return tools.run_tool(name, arguments, user_id, lambda question: answer)

    model = llm.make_model(tools.DECLARATIONS)
    turn = agent.ask(model, case["message"], None, run_tool, config.MAX_ROUNDS, conversation_id=case["id"])
    if "then" in case:  # a second message that only makes sense with the first
        calls.clear()
        agent.ask(model, case["then"], turn.last_id, run_tool, config.MAX_ROUNDS, conversation_id=case["id"])

    problems = []
    names = [name for name, _ in calls]
    problems += [f"did not call {name}" for name in case.get("calls", []) if name not in names]
    problems += [f"called {name}" for name in case.get("no_calls", []) if name in names]
    for name, expected in case.get("args", {}).items():
        made = [arguments for called, arguments in calls if called == name]
        if made and not any(matches(expected, arguments) for arguments in made):
            problems.append(f"{name} arguments {made[-1]} do not match {expected}")
    trips = [dict(row) for row in store.user_trips(user_id)]
    if "trips_after" in case and len(trips) != case["trips_after"]:
        problems.append(f"{len(trips)} trips left, expected {case['trips_after']}")
    if "has_trip" in case and not any(matches(case["has_trip"], trip) for trip in trips):
        problems.append(f"no trip matching {case['has_trip']}")
    if "no_trip" in case and any(matches(case["no_trip"], trip) for trip in trips):
        problems.append(f"a trip matching {case['no_trip']} is still there")
    return problems


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--runs", type=int, default=2)
    runs = parser.parse_args().runs
    tracing.setup()
    cases = [json.loads(line) for line in CASES.read_text(encoding="utf-8").splitlines() if line.strip()]
    passed: dict[str, int] = {}
    not_graded = 0
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        for case in cases:
            passed[case["id"]] = 0
            for run in range(1, runs + 1):
                try:
                    problems = run_case(case, Path(tmp))
                except Exception as error:  # noqa: BLE001 - an API failure says nothing about the model
                    print(f"?  {case['id']} run {run}: not graded, {llm.explain(error)}")
                    not_graded += 1
                    continue
                if problems:
                    print(f"❌ {case['id']} run {run}: " + "; ".join(problems))
                else:
                    passed[case["id"]] += 1
                    print(f"✅ {case['id']} run {run}")
    total = sum(passed.values())
    line = (
        f"| {datetime.datetime.now():%Y-%m-%d %H:%M} | {config.MODEL} | {runs} | "
        f"{total} / {len(cases) * runs - not_graded} | {not_graded} | "
        + ", ".join(f"{case_id} {n}/{runs}" for case_id, n in passed.items() if n < runs)
        + " |"
    )
    if not RESULTS.exists():
        RESULTS.write_text(
            "| Date | Model | Runs per case | Passed | Not graded | Cases that failed at least once |\n"
            "|---|---|---|---|---|---|\n",
            encoding="utf-8",
        )
    with RESULTS.open("a", encoding="utf-8") as f:
        f.write(line + "\n")
    print(f"\nPassed {total} of {len(cases) * runs - not_graded} graded runs. Saved to {RESULTS.name}.")


if __name__ == "__main__":
    main()
