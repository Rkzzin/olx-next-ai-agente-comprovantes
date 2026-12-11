"""`evaluate`: print the report and return 1 when the gate fails.

Gate (Harness de avaliação): training 0 grave, action >= 199/200, complete >= 192/200; on the 8.000:
contract 0 violations, rules check 0 violations, second lock demoted 0, injection 100% unchanged.
Report only: counts per action, review queue size, diff against the previous run."""
from __future__ import annotations

from receipt_agent.config import Paths

MIN_ACTION_HITS = 199
MIN_COMPLETE_HITS = 192


def evaluate(paths: Paths) -> int:
    raise NotImplementedError
