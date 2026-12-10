import json,re,sys
from pathlib import Path
p=Path(".ledger/receipt.json")
v=json.loads(p.read_text())
assert v["schema"]==1 and v["account"]=="fixture-only"
mode, run, applicant, attempt=sys.argv[1:5]
assert re.fullmatch(r"[0-9]+",run) and attempt=="1"
named=("alpha","bravo")
if mode=="propose":
    assert v["available_rows"]==15 and v["records"]==[] and applicant in named
    v["available_rows"]=0
    v["records"]=[{"applicant":applicant,"run":run,"reserved_rows":15}]
    p.write_text(json.dumps(v,sort_keys=True,separators=(",",":"))+"\n")
elif mode in ("loser","verify"):
    assert v["available_rows"]==0 and len(v["records"])==1
    record,=v["records"]
    assert record["run"]==run and record["reserved_rows"]==15 and record["applicant"] in named
    if mode=="loser":
        assert applicant in named and record["applicant"]!=applicant
    print(json.dumps({"phase":mode,"winner":record["applicant"],"reservations":1,"remaining":0,"d1_calls":0,"market_calls":0}))
else: raise SystemExit("invalid phase")
