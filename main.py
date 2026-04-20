import argparse
import json
import sys
import time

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


def run_bespoke(property_name: str, max_tests: int, max_seconds: int) -> int:
    prop = PROPS[property_name]
    started_ns = time.monotonic_ns()
    start = time.time()
    tests = 0
    # Evaluate property over generated examples, stop on first failure
    for _ in range(1, max_tests + 1):
        if time.time() - start > max_seconds:
            break
        example = prop.strategy.example()
        tests += 1
        try:
            ok = True
            if prop.property is not None:
                ok = bool(prop.property(example))
        except Exception as exc:  # Treat exceptions as failures
            emit_result("failed", tests, 0, example, str(exc), started_ns)
            return 0
        if not ok:
            emit_result("failed", tests, 0, example, None, started_ns)
            return 0

    emit_result("passed", tests, 0, None, None, started_ns)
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

    args = parser.parse_args()

    if args.tool != "bespoke":
        print(f"Unknown tool: {args.tool}")
        print(
            "For available properties, see https://github.com/alpaylan/etna-cli/blob/main/docs/workloads/bst.md"
        )
        return 2

    return run_bespoke(args.property, args.tests, args.max_seconds)


if __name__ == "__main__":
    sys.exit(main())
