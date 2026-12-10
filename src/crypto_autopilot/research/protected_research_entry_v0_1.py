"""Prepared exclusive entry dispatch. No workflow or credentials are enabled."""
from __future__ import annotations

from collections.abc import Callable
from typing import Any
import sys


def dispatch_protected_research(
    *, args: Any, runner: Callable[[Any], int] | None,
) -> int | None:
    """Trusted code may inject its protected runner; argparse never creates one.

    None is returned only for explicit legacy invocation without a runner.
    Once the protected path is selected every other path is final: no local
    meter, direct SDK fallback or retry after an uncertain grant.
    """
    guarded = args.require_shared_r2_budget
    if guarded is False and runner is None:
        return None
    if guarded is not True or not callable(runner):
        print("BLOCKED_SHARED_R2: protected entrypoint unavailable", file=sys.stderr)
        return 2
    try:
        result = runner(args)
    except Exception:
        # A denied or ambiguous result may already have consumed a reservation.
        print("BLOCKED_SHARED_R2: protected execution not verified", file=sys.stderr)
        return 2
    if type(result) is not int or result not in (0, 2):
        print("BLOCKED_SHARED_R2: invalid protected result", file=sys.stderr)
        return 2
    return result
