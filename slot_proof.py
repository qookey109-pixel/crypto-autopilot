"""Fixture contract only; has no network or runtime registration."""
from dataclasses import dataclass
import re

HASH=re.compile(r"[0-9a-f]{64}")
HEAD=re.compile(r"[0-9a-f]{40}")

@dataclass(frozen=True)
class Slot:
    checkout: str
    run: str
    attempt: int
    slot: str
    sequence: int
    symbol: str
    cutoff_ms: int
    prior_step: str|None

def check(g, market, registry, account, *, verified_checkpoint, admission, now_ms):
    if admission is not True:
        return "BUDGET_BLOCKED"
    if (not isinstance(g,Slot) or not HEAD.fullmatch(g.checkout) or not g.run.isdecimal()
        or type(g.attempt) is not int or g.attempt!=1 or not g.slot
        or type(g.sequence) is not int or g.sequence not in (1,2) or g.symbol!="BTC_USDT_PERP"
        or type(g.cutoff_ms) is not int or type(now_ms) is not int or not 0<=now_ms-g.cutoff_ms<=30000):
        return "SLOT_UNVERIFIED"
    if (g.sequence==1 and g.prior_step is not None
        or g.sequence==2 and (not isinstance(g.prior_step,str) or not HASH.fullmatch(g.prior_step))):
        return "CHECKPOINT_UNVERIFIED"
    if (not isinstance(market,dict) or market.get("slot")!=g or market.get("authority")!="SYNTHETIC_FIXTURE_ONLY"
        or market.get("provider_shape")!="PIONEX_PUBLIC" or market.get("status")!="VERIFIED"
        or type(market.get("depth_reads")) is not int or market.get("depth_reads")!=1
        or type(market.get("trades_reads")) is not int or market.get("trades_reads")!=1
        or market.get("retry") is not False):
        return "NO_DATA"
    for k in ("depth_ms","trade_ms"):
        t=market.get(k)
        if type(t) is not int or not 0<=g.cutoff_ms-t<=60000:
            return "NO_DATA"
    if (not isinstance(registry,dict) or registry.get("checkout")!=g.checkout
        or registry.get("status")!="VERIFIED" or not isinstance(registry.get("strategies"),list)):
        return "STRATEGY_STATUS_UNKNOWN"
    if registry["strategies"]:
        return "OUTSIDE_EMPTY_REGISTRY_PILOT"
    if (not isinstance(account,dict) or verified_checkpoint is not True or account.get("prior_step")!=g.prior_step
        or not isinstance(account.get("run_lineage"),str) or not HASH.fullmatch(account["run_lineage"])
        or type(account.get("initial_equity_usd")) is not int or account["initial_equity_usd"]!=10000
        or type(account.get("open_positions")) is not int or account["open_positions"]!=0):
        return "CHECKPOINT_UNVERIFIED"
    return "FIXTURE_ACCEPTS_NO_TRADE_CLASSIFICATION"
