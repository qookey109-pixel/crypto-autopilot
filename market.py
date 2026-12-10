"""Fixed, isolated Pionex market schema check. No credentials or trading paths."""
from datetime import datetime, timezone
from http.client import HTTPSConnection
import json
import math
import os
import re
import sys

HOST = "api.pionex.com"
SYMBOL = "BTC_USDT_PERP"
TARGETS = (
    "/api/v1/market/depth?symbol=BTC_USDT_PERP&limit=5",
    "/api/v1/market/trades?symbol=BTC_USDT_PERP&limit=10",
)
MAX_BYTES = 65536
DEADLINE = datetime(2026,12,10,13,5,tzinfo=timezone.utc)
APPROVED_START = datetime(2026,12,10,12,40,tzinfo=timezone.utc)

class Denied(Exception):
    pass

def require(condition, code):
    if not condition:
        raise Denied(code)

def trusted_window(now):
    require(APPROVED_START <= now < DEADLINE, "AUTHORITY_WINDOW_CLOSED")

def positive(value):
    if isinstance(value,bool):
        return False
    try:
        n=float(value)
    except (ValueError,TypeError,OverflowError):
        return False
    return n>0 and math.isfinite(n)

def fresh_ms(value, now_ms):
    return type(value) is int and now_ms-300000 <= value <= now_ms+30000

def body(value):
    require(isinstance(value,dict) and value.get("result") is True
            and isinstance(value.get("data"),dict), "PROVIDER_SCHEMA")
    return value["data"]

def depth(value,now_ms):
    obj=body(value)
    require(fresh_ms(obj.get("updateTime"),now_ms),"DEPTH_TIMESTAMP_UNVERIFIED")
    for side in ("bids","asks"):
        rows=obj.get(side)
        require(isinstance(rows,list) and 1<=len(rows)<=5,"DEPTH_MISSING_SIDE")
        require(all(isinstance(x,list) and len(x)==2 and all(positive(n) for n in x) for x in rows),"DEPTH_LEVEL_INVALID")
    require(float(obj["bids"][0][0])<=float(obj["asks"][0][0]),"DEPTH_CROSSED")

def trades(value,now_ms):
    obj=body(value)
    require(obj.get("symbol",SYMBOL)==SYMBOL,"TRADE_SYMBOL_MISMATCH")
    rows=obj.get("trades")
    require(isinstance(rows,list) and 1<=len(rows)<=10,"TRADES_MISSING_OR_TOO_MANY")
    ids=set()
    times=[]
    for row in rows:
        require(isinstance(row,dict) and row.get("symbol",SYMBOL)==SYMBOL,"TRADE_SYMBOL_MISMATCH")
        ident=row.get("tradeId")
        require(type(ident) in (str,int) and bool(str(ident).strip()) and str(ident) not in ids,"TRADE_ID_INVALID")
        require(row.get("side") in ("BUY","SELL") and positive(row.get("price"))
                and positive(row.get("size")),"TRADE_FIELDS_INVALID")
        require(fresh_ms(row.get("timestamp"),now_ms),"TRADE_TIMESTAMP_UNVERIFIED")
        times.append(row["timestamp"])
        ids.add(str(ident))
    require(times==sorted(times,reverse=True),"TRADE_ORDER_INVALID")

def read_target(target,counters):
    k=TARGETS.index(target)
    require(counters[k]==0,"DUPLICATE_READ")
    trusted_window(datetime.now(timezone.utc))
    counters[k]=1
    conn=HTTPSConnection(HOST,timeout=6)
    try:
        conn.request("GET",target,headers={"Accept":"application/json","User-Agent":"CryptoAutopilot-ReadOnlyConnectivity/1"})
        with conn.getresponse() as response:
            status=response.status
            require(status==200,f"HTTP_{status}")
            b=response.read(MAX_BYTES+1)
            require(len(b)<=MAX_BYTES,"RESPONSE_TOO_LARGE")
            return json.loads(b)
    finally:
        conn.close()

def selftest():
    n=1800000000000
    d={"result":True,"data":{"updateTime":n,"bids":[["1","2"]],"asks":[["2","3"]]}}
    t={"result":True,"data":{"trades":[{"symbol":SYMBOL,"tradeId":"1","side":"BUY","price":"1","size":"2","timestamp":n}]}}
    depth(d,n)
    trades(t,n)
    checks=[lambda:depth(d,n+301000),lambda:trades({"result":False},n),
            lambda:trusted_window(DEADLINE)]
    for test in checks:
        try:
            test()
        except Denied:
            continue
        raise AssertionError("negative fixture accepted")
    print("SCHEMA_AND_EXPIRY_FIXTURES_PASS / provider requests 0")

def probe():
    counters=[0,0]
    phase="GATE"
    passed=[False,False]
    result="NO_RESULT"
    try:
        require(os.environ.get("GITHUB_REPOSITORY")=="qookey109-pixel/crypto-autopilot" and
                os.environ.get("GITHUB_REF")=="refs/heads/isolated/pionex-paper-two-rounds-once-20261210" and
                os.environ.get("GITHUB_RUN_ATTEMPT")=="1" and
                re.fullmatch(r"[0-9]+",os.environ.get("GITHUB_RUN_ID","")) is not None
                and os.environ.get("VERIFIED_ONE_TIME_CLAIM")=="1","JOB_OR_CLAIM_MISMATCH")
        for k,(target,validator) in enumerate(zip(TARGETS,(depth,trades))):
            phase=("DEPTH","TRADES")[k]
            validator(read_target(target,counters),int(datetime.now(timezone.utc).timestamp()*1000))
            passed[k]=True
        result="BOTH_PUBLIC_RESPONSES_VALID"
    except Denied as exc:
        result=str(exc)
    except (OSError,TimeoutError):
        result="TRANSPORT_FAILED"
    except (ValueError,OverflowError):
        result="INVALID_RESPONSE"
    finally:
        print(json.dumps({"probe_status":result,"last_stage":phase,"depth_attempts":counters[0],
                          "trade_attempts":counters[1],"depth_valid":passed[0],"trades_valid":passed[1],
                          "cloudflare_requests":0,"paper_writes":0,"orders":0,"retry":False}))
    return 0 if all(passed) else 2

if __name__=="__main__":
    if sys.argv[1:]==["selftest"]:
        selftest()
    else:
        raise SystemExit("standalone public probe disabled for two-round trial")
