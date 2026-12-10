from pathlib import Path
import json,re,sys
phase,run,attempt=sys.argv[1:]
assert attempt=="1" and re.fullmatch(r"[0-9]+",run)
p=Path(".ledger/receipt.json")
v=json.loads(p.read_text())
assert v["kind"]=="synthetic-only" and v["scope"]=="lost-ack"
debit={"job":"fixed-test-slot","run":run,"reserved":15,"status":"PENDING","refund":False}
if phase=="prepare":
    assert v["remaining"]==15 and not v["debits"]
    v["remaining"]=0
    v["debits"]=[debit]
    p.write_text(json.dumps(v,sort_keys=True,separators=(",",":"))+"\n")
elif phase=="recover":
    assert v["remaining"]==0 and v["debits"]==[debit]
    print(json.dumps({"decision":"HOLD_PENDING","existing_debits":1,"remaining":0,
       "new_reservations":0,"refunds":0,"d1_calls":0,"market_calls":0}))
else:
    raise SystemExit("unrecognized phase")
