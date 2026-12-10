"""D1-free persistence plan boundary. Pure fixture contract; never grants production access."""
from dataclasses import dataclass
from datetime import datetime,timezone

@dataclass(frozen=True)
class Target:
    account: str
    database: str
    run: str
    slot: str
    attempt: int

def evaluate(*, target, observed, plan, budget, scope, now):
    if scope!="DISABLED_DESIGN_FIXTURE":
        return "FORMAL_AUTHORITY_REQUIRED"
    if (not isinstance(target,Target) or type(target.attempt) is not int
        or target.attempt!=1 or not all((target.account,target.database,target.run,target.slot))):
        return "TARGET_UNVERIFIED"
    if not isinstance(plan,dict) or plan.get("target")!=target or plan.get("fixture") is not True:
        return "PLAN_UNVERIFIED"
    if (plan.get("authoritative") is not True or plan.get("pages_complete") is not True
        or plan.get("product_mapping_reviewed") is not True
        or plan.get("product")!="WORKERS_D1"
        or plan.get("entitlements")!=["WORKERS_FREE"]
        or plan.get("change_pending") is not False
        or plan.get("daily_hard_caps") is not True):
        return "PLAN_UNVERIFIED"
    if any(not isinstance(x,datetime) or x.utcoffset() is None for x in (observed,now)):
        return "CLOCK_UNVERIFIED"
    if not 0 <= (now-observed).total_seconds() <=45 or observed.astimezone(timezone.utc).date()!=now.astimezone(timezone.utc).date():
        return "CLOCK_UNVERIFIED"
    if (not isinstance(budget,dict) or budget.get("target")!=target or budget.get("current_day_verified") is not True
        or budget.get("reserved_atomically") is not True or budget.get("cost_scope")!="D1_ONLY"
        or budget.get("activation_allowed") is not False
        or budget.get("r2") is not False or budget.get("workers_invocation") is not False
        or budget.get("public_storage") is not False):
        return "BUDGET_BLOCKED"
    for key in ("rows_read","rows_written_with_indexes","stored_bytes","query_attempts"):
        v=budget.get(key)
        if not isinstance(v,list) or len(v)!=4 or any(type(x) is not int or x<0 for x in v):
            return "BUDGET_BLOCKED"
        used,pending,request,limit=v
        if request<=0 or used+pending+request>limit:
            return "BUDGET_BLOCKED"
    return "FIXTURE_ONLY_D1_GATE_PASS"
