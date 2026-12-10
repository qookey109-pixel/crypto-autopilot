"""One owner-approved, account-bound, read-only subscription observation."""
import hashlib
import http.client
import json
import os
import re
import sys
from datetime import datetime,timezone

ACCOUNT_HASH="dcd102f9d893a5541b8863b7a65bead18821ae38a94726d8c22a944deef3f1b1"
START=datetime(2026,12,10,13,19,tzinfo=timezone.utc)
EXPIRY=datetime(2026,12,10,13,49,tzinfo=timezone.utc)
MAX_BYTES=196608

def evaluate(obj):
    if not isinstance(obj,dict) or obj.get("success") is not True or obj.get("errors")!=[]:
        return "PROVIDER_RESPONSE_UNVERIFIED"
    data,meta=obj.get("result"),obj.get("result_info")
    if not isinstance(data,list) or not isinstance(meta,dict):
        return "PAGINATION_UNVERIFIED"
    if any(type(meta.get(k)) is not int for k in ("page","count","total_count","per_page")):
        return "PAGINATION_UNVERIFIED"
    if (meta["page"]!=1 or meta["count"]!=len(data) or meta["total_count"]!=len(data)
        or meta["per_page"]<=0 or meta["per_page"]<len(data)
        or ("total_pages" in meta and (type(meta["total_pages"]) is not int or meta["total_pages"]!=1))):
        return "PAGINATION_UNVERIFIED"
    classified=[]
    for row in data:
        if not isinstance(row,dict) or not isinstance(row.get("rate_plan"),dict):
            return "SUBSCRIPTION_SHAPE_UNVERIFIED"
        p=row["rate_plan"]
        if not isinstance(p.get("public_name"),str) or not isinstance(row.get("state"),str):
            return "SUBSCRIPTION_SHAPE_UNVERIFIED"
        label=" ".join(p["public_name"].casefold().split())
        if "workers" in label:
            classified.append((label,p,row))
    if not classified:
        return "NO_AFFIRMATIVE_WORKERS_PLAN"
    if len(classified)!=1:
        return "WORKERS_PLAN_AMBIGUOUS"
    name,plan,row=classified[0]
    if name=="workers paid":
        return "WORKERS_PAID_OBSERVED"
    if (name!="workers free" or row["state"] not in ("Provisioned","Paid")
        or plan.get("is_contract") is not False or plan.get("externally_managed") is not False
        or plan.get("scope") not in ("account",None)
        or type(row.get("price")) not in (int,float) or row["price"]!=0):
        return "WORKERS_FREE_NOT_PROVEN"
    return "WORKERS_FREE_SUBSCRIPTION_OBSERVED"

def self_test():
    z={"success":True,"errors":[],"result":[],"result_info":{"page":1,"count":0,"total_count":0,"per_page":50}}
    row={"rate_plan":{"public_name":"Workers Free","is_contract":False,"externally_managed":False,"scope":"account"},
         "state":"Provisioned","price":0}
    full=z|{"result":[row],"result_info":{"page":1,"count":1,"total_count":1,"per_page":50}}
    assert evaluate(z)=="NO_AFFIRMATIVE_WORKERS_PLAN"
    assert evaluate(full)=="WORKERS_FREE_SUBSCRIPTION_OBSERVED"
    assert evaluate(full|{"result_info":full["result_info"]|{"total_count":2}})=="PAGINATION_UNVERIFIED"
    assert evaluate(full|{"result":[row|{"state":"Expired"}]})=="WORKERS_FREE_NOT_PROVEN"
    print("Synthetic parser checks: 4 passed, subscription requests: 0")

def run():
    status="NOT_RUN"
    attempts=0
    http_status=None
    account=os.environ.get("AUTHORIZED_ACCOUNT","").strip()
    token=os.environ.get("EXISTING_BILLING_READ_TOKEN","").strip()
    conn=None
    try:
        if (os.environ.get("GITHUB_REPOSITORY")!="qookey109-pixel/crypto-autopilot"
            or os.environ.get("GITHUB_REF")!="refs/heads/isolated/cloudflare-billing-verify-updated-20261210"
            or os.environ.get("GITHUB_RUN_ATTEMPT")!="1"
            or os.environ.get("VERIFIED_SINGLE_USE_SUBSCRIPTION_CLAIM")!="1"
            or not START<=datetime.now(timezone.utc)<EXPIRY):
            status="AUTHORITY_UNVERIFIED"
        elif not re.fullmatch(r"[a-f0-9]{32}",account) or hashlib.sha256(account.encode("ascii")).hexdigest()!=ACCOUNT_HASH:
            status="ACCOUNT_BINDING_UNVERIFIED"
        elif not re.fullmatch(r"[A-Za-z0-9_-]{20,256}",token):
            status="EXISTING_READ_TOKEN_UNAVAILABLE"
        else:
            conn=http.client.HTTPSConnection("api.cloudflare.com",timeout=8)
            attempts=1
            conn.request("GET",f"/client/v4/accounts/{account}/subscriptions",
                         headers={"Accept":"application/json","Authorization":"Bearer "+token})
            with conn.getresponse() as response:
                http_status=response.status
                if response.status!=200:
                    status=f"HTTP_{response.status}"
                else:
                    data=response.read(MAX_BYTES+1)
                    status="RESPONSE_TOO_LARGE" if len(data)>MAX_BYTES else evaluate(json.loads(data))
    except (OSError,http.client.HTTPException,ValueError,OverflowError):
        status="TRANSPORT_OR_RESPONSE_UNVERIFIED"
    finally:
        if conn is not None:
            conn.close()
    print(json.dumps({"subscription_observation":status,"http_status":http_status,"get_attempts":attempts,"d1_calls":0,"r2_calls":0,
                      "mutations":0,"retry":False,"formal_activation":False}))
    return 0 if status=="WORKERS_FREE_SUBSCRIPTION_OBSERVED" else 2

if sys.argv[1:]==["self-test"]:
    self_test()
elif sys.argv[1:]==["observe"]:
    raise SystemExit(run())
else:
    raise SystemExit("invalid mode")
