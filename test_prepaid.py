import hashlib
import json
import unittest
from unittest.mock import Mock
from paper_d1_evidence_store import GET,INSERT,StoreBlocked
from paper_prepaid_data import PrepaidData,Ticket,Target

class TestBoundary(unittest.TestCase):
    def setUp(self):
        self.target=Target("fixture-account","fixture-db","fixture-job","fixture-slot")
        self.key=("fixture","state","object")
        body='{"x":1}'
        self.hash=hashlib.sha256(body.encode()).hexdigest()
        self.args=(*self.key,self.hash,body)
        self.hw=Mock(return_value=True)
        self.events=[]
        self.factory=Mock(return_value=self.wire)
        self.mode="ok"
    def claim(self,*args):
        self.events.append("debit")
        return self.ticket
    def wire(self,sql,args):
        self.events.append("send")
        rows=[{"sha256":self.hash}] if sql==INSERT else []
        meta={"rows_read":1,"rows_written":3 if sql==INSERT else 0,"size_after":20608}
        if self.mode=="bad":
            del meta["rows_read"]
        return json.dumps({"success":True,"result":[{"success":True,"results":rows,"meta":meta}]}).encode()
    def client(self,enabled=True):
        return PrepaidData(target=self.target,claim=self.claim,recheck=self.hw,factory=self.factory,
            starting_size=20480,enabled=enabled)
    def test_wrong_target_or_no_allowance_blocks_before_factory(self):
        for ticket in (None,Ticket(Target("other","fixture-db","fixture-job","fixture-slot"),1,INSERT,1,3,128),
                       Ticket(self.target,1,GET,1,3,128)):
            self.ticket=ticket
            with self.assertRaises(StoreBlocked):
                self.client().query(INSERT,self.args)
            self.factory.assert_not_called()
        self.assertNotIn("send",self.events)
    def test_logical_insert_not_counted_as_billing_and_overrun_poisoned(self):
        self.ticket=Ticket(self.target,1,INSERT,1,2,128)
        client=self.client()
        with self.assertRaisesRegex(StoreBlocked,"metered ceiling"):
            client.query(INSERT,self.args)
        self.assertEqual(self.events,["debit","send"])
        with self.assertRaises(StoreBlocked):
            client.query(GET,self.key)
        self.assertEqual(self.events,["debit","send"])
    def test_authorized_prepaid_one_send_returns_distinct_meter(self):
        self.ticket=Ticket(self.target,1,INSERT,1,3,128)
        receipt=self.client().query(INSERT,self.args)
        self.assertEqual(receipt.changes,1)
        self.assertEqual(receipt.meter,(1,3,20608))
        self.assertEqual(self.events,["debit","send"])
    def test_disabled_stale_or_wrong_statement_never_spend_or_send(self):
        for mode,sql in (("disabled",INSERT),("stale",INSERT),("invalid","DELETE FROM table")):
            self.hw.return_value=(mode!="stale")
            with self.assertRaises(StoreBlocked):
                self.client(mode!="disabled").query(sql,self.args)
        self.assertEqual(self.events,[])
        self.factory.assert_not_called()
    def test_unknown_response_or_storage_growth_stop_without_retry(self):
        for mode,headroom in (("bad",128),("ok",127)):
            self.events=[]
            self.mode=mode
            self.ticket=Ticket(self.target,1,INSERT,1,3,headroom)
            c=self.client()
            with self.assertRaises(StoreBlocked):
                c.query(INSERT,self.args)
            with self.assertRaises(StoreBlocked):
                c.query(INSERT,self.args)
            self.assertEqual(self.events,["debit","send"])
