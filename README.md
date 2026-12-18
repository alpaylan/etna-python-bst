# etna-python-bst

Binary Search Tree property-based testing workload for
[Etna](https://github.com/alpaylan/etna-cli) (Python, Hypothesis).

## Usage

```
etna experiment create my-exp
etna workload add https://github.com/alpaylan/etna-python-bst
```

## Dependencies

Managed via [`uv`](https://github.com/astral-sh/uv); `main.py`,
`main-sampler.py`, and `main-test.py` are invoked as `uv run ...`.
