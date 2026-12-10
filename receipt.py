from pathlib import Path
import hashlib, json, re, sys
p=Path(".ledger/receipt.json")
given=json.loads(p.read_text())
assert given["version"]==1 and given["kind"]=="synthetic-only" and given["target"]=="fixture-not-a-live-account"
if len(sys.argv)!=4 or not re.fullmatch(r"[0-9]+",sys.argv[2]) or sys.argv[3]!="1":
    raise SystemExit("one scoped attempt only")
mode, run=sys.argv[1:3]
slot="fixture-"+run
debit={"slot":slot,"reads":12,"writes":15,"storage_bytes":900,
       "terminal_state":"PENDING_NO_AUTOMATIC_REFUND","account":"fixture-only"}
if mode=="reserve":
    assert given["debits"]==[], "non-empty ledger: refuse additional write"
    given["debits"].append(debit)
    p.write_text(json.dumps(given,sort_keys=True,separators=(",",":"))+"\n")
elif mode=="reopen":
    assert given["debits"]==[debit], "missing/changed/duplicate reservation after fresh checkout"
    assert sum(d["writes"] for d in given["debits"])==15
    assert sum(d["slot"]==slot for d in given["debits"])==1
else:
    raise SystemExit("unexpected phase")
print(json.dumps({"phase":mode,"debits":len(given["debits"]),"reserved_writes":15,
                  "receipt_sha256":hashlib.sha256(p.read_bytes()).hexdigest(),
                  "market_calls":0,"d1_calls":0},sort_keys=True))
