import argparse
import json
import sys
import time

from hypothesis import HealthCheck, Phase, Verbosity, given, seed
from hypothesis import settings as settings_decorator

from sampling import (
    sample_insert_valid,
    sample_delete_valid,
    sample_union_valid,
    sample_insert_post,
    sample_delete_post,
    sample_union_post,
    sample_insert_model,
    sample_delete_model,
    sample_union_model,
    sample_insert_insert,
    sample_insert_delete,
    sample_insert_union,
    sample_delete_insert,
    sample_delete_delete,
    sample_delete_union,
    sample_union_delete_insert,
    sample_union_union_idempotent,
    sample_union_union_assoc,
)

# Mapping from string names to Property(strategy, property) objects
PROPS = {
    "InsertValid": sample_insert_valid,
    "DeleteValid": sample_delete_valid,
    "UnionValid": sample_union_valid,
    "InsertPost": sample_insert_post,
    "DeletePost": sample_delete_post,
    "UnionPost": sample_union_post,
    "InsertModel": sample_insert_model,
    "DeleteModel": sample_delete_model,
    "UnionModel": sample_union_model,
    "InsertInsert": sample_insert_insert,
    "InsertDelete": sample_insert_delete,
    "InsertUnion": sample_insert_union,
    "DeleteInsert": sample_delete_insert,
    "DeleteDelete": sample_delete_delete,
    "DeleteUnion": sample_delete_union,
    "UnionDeleteInsert": sample_union_delete_insert,
    "UnionUnionIdempotent": sample_union_union_idempotent,
    "UnionUnionAssoc": sample_union_union_assoc,
}


def emit_result(
    status: str,
    tests: int,
    discards: int,
    counterexample,
    error,
    started_ns: int,
) -> None:
    elapsed_ns = time.monotonic_ns() - started_ns
    result = {
        "counterexample": None if counterexample is None else str(counterexample),
        "discards": discards,
        "error": error,
        "execution_time": None,
        "generation_time": None,
        "shrinking_time": None,
        "status": status,
        "tests": tests,
        "time": f"{elapsed_ns}ns",
    }
    print(json.dumps(result))


class BugFound(Exception):
    """Raised from inside the @given test to stop the campaign at the first
    failing example; the result line is already printed."""


class BudgetExceeded(Exception):
    """Raised when --max-seconds runs out before a bug is found."""


def run_bespoke(
    property_name: str, max_tests: int, max_seconds: int, seed_value: int | None
) -> int:
    prop = PROPS[property_name]
    started_ns = time.monotonic_ns()
    start = time.time()
    state = {"tests": 0, "failed": False}

    def check(example):
        if state["failed"]:
            # Hypothesis replays the failing example once after the campaign
            # stops; it is not a new test, so don't count or report it again.
            raise BugFound
        state["tests"] += 1
        if time.time() - start > max_seconds:
            raise BudgetExceeded
        try:
            ok = True
            if prop.property is not None:
                ok = bool(prop.property(example))
        except Exception as exc:  # Treat exceptions as failures
            state["failed"] = True
            emit_result("failed", state["tests"], 0, example, str(exc), started_ns)
            raise BugFound from None
        if not ok:
            state["failed"] = True
            emit_result("failed", state["tests"], 0, example, None, started_ns)
            raise BugFound

    # Evaluate the property over Hypothesis-generated examples through its
    # real API (@given + @seed), stopping at the first failure. The seed
    # makes the trial reproducible: same seed, same examples, same result.
    @settings_decorator(
        database=None,
        max_examples=max_tests,
        deadline=None,
        phases=(Phase.generate,),
        suppress_health_check=list(HealthCheck),
        verbosity=Verbosity.quiet,
    )
    @given(prop.strategy)
    def campaign(example):
        check(example)

    if seed_value is not None:
        campaign = seed(seed_value)(campaign)

    try:
        campaign()
    except BudgetExceeded:
        pass
    except BugFound:
        return 0

    emit_result("passed", state["tests"], 0, None, None, started_ns)
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(
        prog="bst",
        description=(
            "ETNA BST workload for Python.\n"
            "Usage: bst <tool> <property>. Available tool: bespoke."
        ),
    )
    parser.add_argument("tool", type=str, choices=["bespoke"], help="Testing tool")
    parser.add_argument(
        "property",
        type=str,
        choices=list(PROPS.keys()),
        help="Name of the property to run",
    )
    parser.add_argument(
        "-n",
        "--tests",
        type=int,
        default=20000,
        help="Maximum number of tests to run (default: 20000)",
    )
    parser.add_argument(
        "--max-seconds",
        type=int,
        default=3600,
        help="Maximum wall-clock seconds to run (default: 3600)",
    )
    parser.add_argument(
        "--seed",
        type=int,
        default=None,
        help="Seed Hypothesis's generator (etna passes each trial a seed). "
        "The same seed reproduces the same trial: same tests count and "
        "counterexample.",
    )

    args = parser.parse_args()

    if args.tool != "bespoke":
        print(f"Unknown tool: {args.tool}")
        print(
            "For available properties, see https://github.com/alpaylan/etna-cli/blob/main/docs/workloads/bst.md"
        )
        return 2

    return run_bespoke(args.property, args.tests, args.max_seconds, args.seed)


if __name__ == "__main__":
    sys.exit(main())
