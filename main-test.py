"""`test` capability runner: replay serialized cases through a property.

Reads `${inputs}`: the path of a file holding the inputs as one
s-expression list, `(s1 s2 ...)`. Each element is one test case in the
workload's own textual format — the same format `main-sampler.py` prints
and the `solve` step's counterexamples use, e.g. `((T E 2 1 E) 0 2 0)` for
a BST case. Runs `${property}` over every case, in order, stopping at the
first failure, and prints one JSON result line, like `main.py` does. A case
whose precondition doesn't hold (a tree that isn't a BST) counts as
discarded.
"""

import argparse
import sys
import time
from pathlib import Path

from impl import BST, E, T
from main import PROPS, emit_result
from spec import is_bst

# Case shapes, mirroring the strategies in sampling.py: "t" is a tree, "i"
# an integer. A case `(s1 s2 ...)` has one element per shape entry, in
# order; single-tree properties take the tree itself as the case.
SHAPES = {
    "InsertValid": "tii",
    "DeleteValid": "ti",
    "UnionValid": "tt",
    "InsertPost": "tiii",
    "DeletePost": "tii",
    "UnionPost": "tti",
    "InsertModel": "tii",
    "DeleteModel": "ti",
    "UnionModel": "tt",
    "InsertInsert": "tiiii",
    "InsertDelete": "tiii",
    "InsertUnion": "ttii",
    "DeleteInsert": "tiii",
    "DeleteDelete": "tii",
    "DeleteUnion": "tti",
    "UnionDeleteInsert": "ttii",
    "UnionUnionIdempotent": "t",
    "UnionUnionAssoc": "ttt",
}


class CaseError(ValueError):
    """A case (or the input list) doesn't parse."""


# A small s-expression reader: `(T E 2 1 E)`, `E`, `(E)`, `-3`, `(a b c)`.
def parse_sexprs(text: str) -> list:
    """Parse `text` into a list of top-level s-expression datums.

    A datum is a list of datums (for `(...)`) or an atom (an integer or a
    symbol such as `E` or `T`).
    """
    tokens = []
    i, n = 0, len(text)
    while i < n:
        c = text[i]
        if c.isspace():
            i += 1
        elif c in "()":
            tokens.append(c)
            i += 1
        else:
            j = i
            while j < n and not text[j].isspace() and text[j] not in "()":
                j += 1
            tokens.append(text[i:j])
            i = j

    def read(pos: int) -> tuple[object, int]:
        if pos >= len(tokens):
            raise CaseError("unbalanced s-expression: unexpected end of input")
        tok = tokens[pos]
        if tok == "(":
            items = []
            pos += 1
            while pos < len(tokens) and tokens[pos] != ")":
                item, pos = read(pos)
                items.append(item)
            if pos >= len(tokens):
                raise CaseError("unbalanced s-expression: missing ')'")
            return items, pos + 1
        if tok == ")":
            raise CaseError("unbalanced s-expression: unexpected ')'")
        try:
            return int(tok), pos + 1
        except ValueError:
            return tok, pos + 1

    datums = []
    pos = 0
    while pos < len(tokens):
        datum, pos = read(pos)
        datums.append(datum)
    return datums


def parse_tree(datum: object) -> BST:
    """Read a tree: `E`/`(E)` for empty, `(T left key value right)` for a node."""
    if datum == "E":
        return E()
    if isinstance(datum, list):
        if len(datum) == 1 and datum[0] == "E":
            return E()
        if len(datum) == 5 and datum[0] == "T":
            left, key, value, right = datum[1], datum[2], datum[3], datum[4]
            if not isinstance(key, int) or not isinstance(value, int):
                raise CaseError(f"tree key and value must be integers: {datum!r}")
            return T(key, value, parse_tree(left), parse_tree(right))
    raise CaseError(f"not a tree: {datum!r}")


def format_tree(t: BST) -> str:
    """Print a tree the way `main-sampler.py` and the `solve` step do."""
    return str(t)


def parse_case(property_name: str, datum: object) -> tuple:
    """Parse one case into the property's positional arguments."""
    shape = SHAPES[property_name]
    if len(shape) == 1 and shape == "t":
        return (parse_tree(datum),)
    if not isinstance(datum, list):
        raise CaseError(f"case for {property_name} must be a list: {datum!r}")
    if len(datum) != len(shape):
        raise CaseError(
            f"case for {property_name} needs {len(shape)} elements, got {len(datum)}: {datum!r}"
        )
    args = []
    for kind, element in zip(shape, datum):
        if kind == "t":
            args.append(parse_tree(element))
        else:
            if not isinstance(element, int):
                raise CaseError(f"expected an integer: {element!r}")
            args.append(element)
    return tuple(args)


def format_case(args: tuple) -> str:
    """Print a case back in the input format (trees and integers)."""
    if len(args) == 1:
        return format_tree(args[0])
    return "(" + " ".join(format_tree(a) if isinstance(a, (T, E)) else str(a) for a in args) + ")"


def precondition(args: tuple, shape: str) -> bool:
    """Every tree argument of the case must be a BST (the `implies` guard of
    the properties in spec.py)."""
    return all(is_bst(a) for a, k in zip(args, shape) if k == "t")


def main() -> int:
    parser = argparse.ArgumentParser(
        prog="bst-test",
        description="Run a property over a list of serialized cases.",
    )
    parser.add_argument(
        "inputs",
        type=str,
        help="Path of a file holding the inputs as one s-expression list, "
        "or the list itself",
    )
    parser.add_argument(
        "property",
        type=str,
        choices=list(PROPS.keys()),
        help="Name of the property to run",
    )
    args = parser.parse_args()

    started_ns = time.monotonic_ns()
    text = Path(args.inputs).read_text() if Path(args.inputs).exists() else args.inputs

    try:
        cases = parse_sexprs(text)
        if len(cases) != 1 or not isinstance(cases[0], list):
            raise CaseError("inputs must be one s-expression list of cases")
        parsed = [parse_case(args.property, case) for case in cases[0]]
    except CaseError as exc:
        emit_result("aborted", 0, 0, None, f"failed to parse inputs: {exc}", started_ns)
        return 1

    shape = SHAPES[args.property]
    prop_fn = PROPS[args.property].property
    passed = discarded = 0
    for case_args in parsed:
        if not precondition(case_args, shape):
            discarded += 1
            continue
        passed += 1
        try:
            ok = bool(prop_fn(case_args))
        except Exception as exc:
            emit_result(
                "failed", passed + discarded, discarded, format_case(case_args), str(exc), started_ns
            )
            return 1
        if not ok:
            emit_result(
                "failed", passed + discarded, discarded, format_case(case_args), None, started_ns
            )
            return 1

    emit_result("passed", passed + discarded, discarded, None, None, started_ns)
    return 0


if __name__ == "__main__":
    sys.exit(main())
