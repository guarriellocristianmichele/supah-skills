"""Benchmark of common(): the same input on every run."""
from common import common

a = list(range(0, 12000, 2))
b = list(range(0, 12000, 3))
assert len(common(a, b)) == 2000
