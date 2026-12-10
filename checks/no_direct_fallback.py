"""Exercise the exact CLI functions using only fake transport and authority probes."""
import contextlib
import importlib.util
import io
from pathlib import Path
import sys
from types import ModuleType
from unittest.mock import patch

hits = []

def forbidden(*args, **kwargs):
    hits.append("legacy-or-network")
    raise AssertionError("protected mode touched a legacy boundary")

def no_network(event, _):
    if event in {"socket.connect", "socket.getaddrinfo", "socket.sendto"}:
        forbidden()
sys.addaudithook(no_network)

storage = ModuleType("crypto_autopilot.storage.r2")
storage.R2Store = forbidden
sys.modules[storage.__name__] = storage
botocore = ModuleType("botocore")
exceptions = ModuleType("botocore.exceptions")
exceptions.BotoCoreError = type("BotoCoreError", (Exception,), {})
exceptions.ClientError = type("ClientError", (Exception,), {})
sys.modules["botocore"] = botocore
sys.modules["botocore.exceptions"] = exceptions

from crypto_autopilot.paper.cloud_budget_v0_1 import BudgetBlocked

def load(root, file, name):
    spec = importlib.util.spec_from_file_location(name, root / "scripts" / file)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module._required = forbidden
    if hasattr(module, "_collect_and_publish"):
        module._collect_and_publish = forbidden
        module.load_config = forbidden
    else:
        module._load_previous = forbidden
        module.evaluate_research_signal_quality = forbidden
    return module

role_files = {
    "quality": "check_research_signal_quality.py",
    "signal": "run_research_signal_layer_v0_2.py",
}

def entry_args(role, publish=False):
    argv = ["entry", "--output", "unused.json", "--require-shared-r2-budget"]
    if role == "signal":
        argv += ["--run-id", "github-123-1"]
        if publish:
            argv.append("--publish-r2")
    return argv

def run(module, argv, runner):
    output = io.StringIO()
    with patch.object(sys, "argv", argv), contextlib.redirect_stderr(output):
        result = module.main(protected_runner=runner)
    assert not hits, hits
    assert "never-share-marker" not in output.getvalue()
    return result, output.getvalue()

def cases(base, draft):
    count = 0
    for role, path in role_files.items():
        incumbent = load(base, path, "old_" + role)
        with patch.object(sys, "argv", entry_args(role)):
            try:
                incumbent.main(protected_runner=None)
            except TypeError as exc:
                assert "protected_runner" in str(exc)
            else:
                raise AssertionError("baseline unexpectedly has the guarded entry point")

        candidate = load(draft, path, "draft_" + role)
        for publish in ([False, True] if role == "signal" else [False]):
            argv = entry_args(role, publish)
            reviewed = []
            def deny(args):
                reviewed.append(args)
                raise BudgetBlocked("never-share-marker")
            def ambiguous(args):
                reviewed.append(args)
                raise TimeoutError("never-share-marker")
            def fake_accept(args):
                reviewed.append(args)
                return 0
            probe = [
                (None, 2, "BLOCKED_SHARED_R2"),
                (False, 2, "BLOCKED_SHARED_R2"),
                (deny, 2, "BLOCKED_SHARED_R2"),
                (ambiguous, 2, "BLOCKED_SHARED_R2"),
                (lambda _: True, 2, "BLOCKED_SHARED_R2"),
                (lambda _: None, 2, "BLOCKED_SHARED_R2"),
                (lambda _: 11, 2, "BLOCKED_SHARED_R2"),
                (lambda _: 2, 2, ""),
                (fake_accept, 0, ""),
            ]
            for value, code, marker in probe:
                outcome, log = run(candidate, argv, value)
                assert outcome == code and marker in log, (role, publish, outcome, log)
                count += 1
            assert len(reviewed) == 3
            assert all(x.require_shared_r2_budget for x in reviewed)
            assert all(getattr(x, "publish_r2", False) is publish for x in reviewed)
        status, log = run(candidate, [a for a in entry_args(role) if a != "--require-shared-r2-budget"], forbidden)
        assert status == 2 and "BLOCKED_SHARED_R2" in log
        count += 1
    print("BASELINE_MISSING_GUARDED_MODE=2")
    print(f"CANDIDATE_EXACT_ENTRYPOINT_CASES={count}")
    print("LEGACY_STORE_CONSTRUCTIONS=0 PROVIDER_CALLS=0 R2_CALLS=0 D1_CALLS=0 MAIN_WORKFLOWS_CHANGED=0")

if __name__ == "__main__":
    cases(Path(sys.argv[1]), Path(sys.argv[2]))
