"""Actual local payout-reconciliation CLI with synthetic aggregate records."""
import copy
import hashlib
import json
import os
from pathlib import Path
import random
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / "skills/business-model"
SCRIPT = SKILL / "scripts/reconcile_payouts.py"
DIFFERENT = SKILL / "assets/payout-reconcile-input.json"
MATCHED = SKILL / "assets/payout-reconcile-matched.json"
STATES = ("no_linked_receipts", "partial_amount", "equal_amount", "excess_amount")
DUE = ("not_applicable", "not_declared", "before_declared_due", "on_declared_due", "past_declared_due")
AMOUNTS = ("expected_net_krw", "linked_received_krw", "difference_krw", "shortfall_krw", "excess_krw")


class PayoutReconciliation(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="kindie payout ")
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.path = self.root/"PRIVATE_PATH input.json"
        self.doc = json.loads(DIFFERENT.read_text(encoding="utf-8"))
        self.save()

    def save(self, value=None):
        self.path.write_text(json.dumps(self.doc if value is None else value, ensure_ascii=True),
                             encoding="utf-8")

    def call(self, output="json", path=None, extra=(), env=None):
        args = [sys.executable,"-B",str(SCRIPT),"--input",str(self.path if path is None else path)]
        if output is not None:
            args += ["--output",output]
        return subprocess.run([*args,*extra],cwd=ROOT,capture_output=True,
                              env={**os.environ,"PYTHONDONTWRITEBYTECODE":"1",**(env or {})},timeout=30)

    def snapshot(self):
        return {p.name:(p.lstat().st_mode,p.lstat().st_mtime_ns,p.lstat().st_size,
                        hashlib.sha256(p.read_bytes()).hexdigest() if p.is_file() and not p.is_symlink() else None)
                for p in self.root.iterdir()}

    def invalid(self,result):
        self.assertEqual(result.returncode,2,result.stderr)
        self.assertEqual(result.stdout,b"")
        self.assertTrue(result.stderr)
        for value in (b"PRIVATE_PATH",b"PRIVATE_VALUE",b"Traceback"):
            self.assertNotIn(value,result.stderr)

    def model(self, doc):
        statement_rows = []
        due_date = doc["basis"]["as_of_date"]
        for statement in sorted(doc["statements"],key=lambda x:x["id"]):
            linked = sorted([v for v in doc["receipts"] if v["statement_id"]==statement["id"]],
                            key=lambda x:(x["received_date"],x["id"]))
            actual = sum(v["amount_krw"] for v in linked)
            expected = statement["expected_net_krw"]
            difference = actual-expected
            missing,extra = max(expected-actual,0),max(actual-expected,0)
            state = ("no_linked_receipts" if not linked else "partial_amount" if actual<expected
                     else "equal_amount" if actual==expected else "excess_amount")
            due = statement["declared_due_date"]
            if missing==0:
                signal="not_applicable"
            elif due is None:
                signal="not_declared"
            elif due>due_date:
                signal="before_declared_due"
            elif due==due_date:
                signal="on_declared_due"
            else:
                signal="past_declared_due"
            statement_rows.append({**statement,"linked_received_krw":actual,"difference_krw":difference,
                                   "shortfall_krw":missing,"excess_krw":extra,"amount_state":state,
                                   "shortfall_due_state":signal,"linked_receipt_count":len(linked),
                                   "linked_receipts":linked})
        def summary(rows):
            return {"statement_count":len(rows),"linked_receipt_count":sum(len(x["linked_receipts"])for x in rows),
                    "declared_amount_totals":{key:sum(x[key] for x in rows)for key in AMOUNTS},
                    "amount_state_counts":{key:len([x for x in rows if x["amount_state"]==key])for key in STATES},
                    "shortfall_due_state_counts":{key:len([x for x in rows if x["shortfall_due_state"]==key])for key in DUE}}
        unlinked=sorted([x for x in doc["receipts"] if x["statement_id"] is None],
                        key=lambda x:(x["received_date"],x["id"]))
        summary_all=summary(statement_rows)
        summary_all.update(receipt_count=len(doc["receipts"]),unallocated_receipt_count=len(unlinked),
                           unallocated_received_krw=sum(x["amount_krw"] for x in unlinked),
                           all_provided_receipts_krw=sum(x["amount_krw"] for x in doc["receipts"]))
        status=("no_records" if not doc["statements"] and not doc["receipts"]
                else "review_required" if unlinked or any(x["amount_state"]!="equal_amount" for x in statement_rows)
                else "declared_amounts_match")
        return {"schema_version":1,"scope":"local_declared_payout_reconciliation","status":status,
                "data_verified":False,"external_actions_performed":False,"basis":doc["basis"],
                "overall":summary_all,
                "by_source":[{"source":source,**summary([x for x in statement_rows if x["source"]==source])}
                             for source in sorted({x["source"] for x in statement_rows})],
                "statements":statement_rows,"unallocated_receipts":unlinked}

    def report(self,result,doc=None):
        model=self.model(self.doc if doc is None else doc)
        status=0 if model["status"]=="declared_amounts_match" else 1
        self.assertEqual(result.returncode,status,result.stderr)
        self.assertEqual(result.stderr,b"")
        self.assertTrue(result.stdout.endswith(b"\n"))
        self.assertNotIn(b"\r",result.stdout)
        self.assertNotIn(b"PRIVATE_PATH",result.stdout)
        report=json.loads(result.stdout)
        self.assertEqual(report,model)
        totals=report["overall"]["declared_amount_totals"]
        self.assertEqual(totals["difference_krw"],totals["linked_received_krw"]-totals["expected_net_krw"])
        self.assertEqual(totals["difference_krw"],totals["excess_krw"]-totals["shortfall_krw"])
        return report

    def test_actual_documented_difference_example(self):
        before=self.snapshot()
        r=self.report(self.call())
        self.assertEqual(r["status"],"review_required")
        self.assertEqual(r["overall"]["declared_amount_totals"],
                         {"expected_net_krw":230000,"linked_received_krw":190000,"difference_krw":-40000,
                          "shortfall_krw":50000,"excess_krw":10000})
        self.assertEqual(r["overall"]["all_provided_receipts_krw"],195000)
        self.assertEqual(r["overall"]["unallocated_received_krw"],5000)
        self.assertEqual([(x["id"],x["amount_state"],x["shortfall_due_state"]) for x in r["statements"]],
                         [("ads-jan","equal_amount","not_applicable"),
                          ("store-a-feb","no_linked_receipts","before_declared_due"),
                          ("store-a-jan","partial_amount","past_declared_due"),
                          ("store-b-jan","excess_amount","not_applicable")])
        self.assertEqual(self.snapshot(),before)

    def test_actual_documented_match_and_split_receipts(self):
        self.doc=json.loads(MATCHED.read_text(encoding="utf-8")); self.save()
        r=self.report(self.call())
        self.assertEqual(r["status"],"declared_amounts_match")
        self.assertEqual(r["overall"]["declared_amount_totals"],
                         {"expected_net_krw":130000,"linked_received_krw":130000,
                          "difference_krw":0,"shortfall_krw":0,"excess_krw":0})
        self.assertEqual(r["overall"]["receipt_count"],3)
        self.assertEqual(r["statements"][1]["linked_receipt_count"],2)
        self.assertIs(r["data_verified"],False)

    def test_exact_net_zero_cannot_cancel_shortfalls_and_excess(self):
        self.doc["statements"]=self.doc["statements"][:2]
        self.doc["statements"][0]["expected_net_krw"]=100
        self.doc["statements"][1]["expected_net_krw"]=100
        self.doc["receipts"]=self.doc["receipts"][:2]
        self.doc["receipts"][0]["amount_krw"]=90
        self.doc["receipts"][1].update(amount_krw=110,statement_id="store-a-feb")
        self.save(); r=self.report(self.call())
        self.assertEqual(r["overall"]["declared_amount_totals"],
                         {"expected_net_krw":200,"linked_received_krw":200,"difference_krw":0,
                          "shortfall_krw":10,"excess_krw":10})
        self.assertEqual(r["status"],"review_required")

    def test_unallocated_never_guessed_to_cover_missing(self):
        self.doc["statements"]=self.doc["statements"][:1]
        self.doc["receipts"]=[{"id":"same-date-and-amount","statement_id":None,
                              "received_date":"2027-02-15","amount_krw":100000}]
        self.save(); r=self.report(self.call())
        self.assertEqual(r["statements"][0]["amount_state"],"no_linked_receipts")
        self.assertEqual(r["statements"][0]["shortfall_krw"],100000)
        self.assertEqual(r["overall"]["all_provided_receipts_krw"],100000)
        self.assertEqual(r["overall"]["declared_amount_totals"]["linked_received_krw"],0)
        self.assertEqual(r["unallocated_receipts"],self.doc["receipts"])
        self.assertEqual(r["status"],"review_required")

    def test_no_records_and_only_unallocated_are_not_clean(self):
        self.doc["statements"]=[];self.doc["receipts"]=[]
        self.save();r=self.report(self.call())
        self.assertEqual(r["status"],"no_records")
        self.assertEqual(set(r["overall"]["declared_amount_totals"].values()),{0})
        self.assertEqual(r["statements"],[])
        self.doc["receipts"]=[{"id":"observed","statement_id":None,"received_date":"2027-02-28","amount_krw":1}]
        self.save();r=self.report(self.call());self.assertEqual(r["status"],"review_required")
        self.assertEqual(r["overall"]["all_provided_receipts_krw"],1)
        self.assertEqual(r["overall"]["unallocated_received_krw"],1)

    def test_due_states_without_guarantees_or_historic_inference(self):
        base=self.doc["statements"][0]
        self.doc["statements"]=[{**base,"id":ident,"declared_due_date":due} for ident,due in (
            ("before","2027-03-01"),("today","2027-02-28"),("past","2027-02-27"),("unset",None),
            ("equal","2027-02-10"),("excess","2027-03-01"))]
        self.doc["receipts"]=[{"id":"r-equal","statement_id":"equal","received_date":"2027-02-28","amount_krw":base["expected_net_krw"]},
                             {"id":"r-excess","statement_id":"excess","received_date":"2027-02-28","amount_krw":base["expected_net_krw"]+1}]
        self.save();r=self.report(self.call())
        actual={x["id"]:x["shortfall_due_state"]for x in r["statements"]}
        self.assertEqual(actual,{"before":"before_declared_due","today":"on_declared_due","past":"past_declared_due",
                                 "unset":"not_declared","equal":"not_applicable","excess":"not_applicable"})

    def test_date_boundaries_and_no_implicit_temporal_matching(self):
        for dat in ("1900-01-01","2000-02-29","9999-12-31"):
            self.doc["basis"]["as_of_date"]=dat
            self.doc["statements"]=[{"id":"local","source":"source","statement_date":dat,
                                     "expected_net_krw":1,"declared_due_date":dat}]
            self.doc["receipts"]=[{"id":"local","statement_id":"local","received_date":dat,"amount_krw":1}]
            self.save();self.report(self.call())
        # Earlier receipt and later-issued statement may be explicitly linked;
        # no automatic ordering/rule inference other than as-of bounds.
        self.doc["statements"][0].update(statement_date="9999-12-31",declared_due_date="1900-01-01")
        self.doc["receipts"][0]["received_date"]="1900-01-01"
        self.save();r=self.report(self.call());self.assertEqual(r["status"],"declared_amounts_match")

    def test_order_independence_and_text_default_utf8(self):
        before=self.call().stdout;text=self.call("text",env={"PYTHONIOENCODING":"ascii","PYTHONUTF8":"0"})
        self.assertEqual(text.returncode,1)
        self.assertEqual(self.call(None).stdout,text.stdout)
        self.assertIn("부족합 50000 | 초과합 10000".encode(),text.stdout)
        self.assertNotIn(b"\r",text.stdout)
        self.doc=dict(reversed(list(self.doc.items())))
        self.doc["basis"]=dict(reversed(list(self.doc["basis"].items())))
        for key in ("statements","receipts"):
            self.doc[key]=[dict(reversed(list(row.items()))) for row in reversed(self.doc[key])]
        self.save();self.assertEqual(self.call().stdout,before)
        self.assertEqual(self.call("text").stdout,text.stdout)

    def test_max_counts_exact_aggregate_and_limits(self):
        expected=10**12
        self.doc["statements"]=[
            {"id":f"s{i:03}","source":f"source-{i%16}","statement_date":"2027-02-01",
             "expected_net_krw":expected,"declared_due_date":"2027-02-28"}
            for i in range(256)]
        self.doc["receipts"]=[
            {"id":f"r{i:04}","statement_id":f"s{i//4:03}","received_date":"2027-02-28","amount_krw":expected}
            for i in range(1024)]
        self.save();self.assertLess(self.path.stat().st_size,256*1024)
        report=self.report(self.call())
        self.assertEqual(report["overall"]["declared_amount_totals"],
                         {"expected_net_krw":256*expected,"linked_received_krw":1024*expected,
                          "difference_krw":768*expected,"shortfall_krw":0,"excess_krw":768*expected})
        self.doc["receipts"].append({**self.doc["receipts"][0],"id":"overflow"})
        self.save();self.invalid(self.call())
        self.doc["receipts"].pop()
        self.doc["statements"].append({**self.doc["statements"][0],"id":"overflow"})
        self.save();self.invalid(self.call())

    def test_seeded_varied_models_and_exact_source_totals(self):
        rng=random.Random(29)
        for i in range(12):
            self.doc["statements"]=[{"id":f"s{j}","source":f"source-{j%3}","statement_date":"2027-02-05",
                                     "declared_due_date":rng.choice([None,"2027-02-28","2027-01-04","2027-03-01"]),
                                     "expected_net_krw":rng.choice([1,100,10**12,rng.randrange(1,10000)])}
                                    for j in range(i%6)]
            ids=[None,*[x["id"]for x in self.doc["statements"]]]
            self.doc["receipts"]=[{"id":f"r{j}","statement_id":rng.choice(ids),
                                   "received_date":"2027-02-20","amount_krw":rng.choice([1,100,10**12,rng.randrange(1,10000)])}
                                  for j in range(i%8)]
            rng.shuffle(self.doc["receipts"]);rng.shuffle(self.doc["statements"])
            self.save();self.report(self.call())

    def test_invalid_schema_ids_dates_amounts_and_late_receipts_atomic(self):
        edits=[
            lambda d:d.update(schema_version=True), lambda d:d.update(schema_version=2),
            lambda d:d.update(PRIVATE_VALUE="PRIVATE_VALUE"),lambda d:d.pop("basis"),
            lambda d:d["basis"].update(currency="USD"),lambda d:d["basis"].update(amount_unit="cent"),
            lambda d:d["basis"].update(timezone="UTC"),lambda d:d["basis"].update(as_of_date="2027-02-29"),
            lambda d:d["basis"].update(as_of_date="2027-2-28"),lambda d:d.update(statements={}),
            lambda d:d.update(receipts={}),lambda d:d["statements"].append(copy.deepcopy(d["statements"][0])),
            lambda d:d["statements"][0].update(id="A"),lambda d:d["statements"][0].update(id="a"*64),
            lambda d:d["statements"][0].update(source="한글"),lambda d:d["statements"][0].update(source="a"*33),
            lambda d:d["statements"][0].update(statement_date="2027-03-01"),
            lambda d:d["statements"][0].update(statement_date="1899-12-31"),
            lambda d:d["statements"][0].update(declared_due_date="2027-02-29"),
            lambda d:d["statements"][0].update(declared_due_date=True),
            lambda d:d["statements"][0].update(expected_net_krw=0),
            lambda d:d["statements"][0].update(expected_net_krw=-1),
            lambda d:d["statements"][0].update(expected_net_krw=10**12+1),
            lambda d:d["statements"][0].update(expected_net_krw="100"),
            lambda d:d["statements"][0].update(expected_net_krw=1.0),
            lambda d:d["statements"][0].update(expected_net_krw=True),
            lambda d:d["statements"][0].update(person="PRIVATE_VALUE"),
            lambda d:d["receipts"][-1].update(id="r-a1"),
            lambda d:d["receipts"][-1].update(id="a--b"),
            lambda d:d["receipts"][-1].update(statement_id="unknown"),
            lambda d:d["receipts"][-1].update(statement_id=""),
            lambda d:d["receipts"][-1].update(statement_id=False),
            lambda d:d["receipts"][-1].update(received_date="2027-03-01"),
            lambda d:d["receipts"][-1].update(received_date="2027-02-29"),
            lambda d:d["receipts"][-1].update(amount_krw=0),
            lambda d:d["receipts"][-1].update(amount_krw=-1),
            lambda d:d["receipts"][-1].update(amount_krw=10**12+1),
            lambda d:d["receipts"][-1].update(amount_krw=True),
            lambda d:d["receipts"][-1].update(amount_krw="1"),
            lambda d:d["receipts"][-1].update(amount_krw=1.0),
            lambda d:d["receipts"][-1].update(account="PRIVATE_VALUE"),
            lambda d:d["receipts"][-1].pop("statement_id"),
        ]
        for i,edit in enumerate(edits):
            with self.subTest(index=i):
                doc=copy.deepcopy(self.doc);edit(doc);self.save(doc)
                before=self.snapshot();self.invalid(self.call());self.assertEqual(self.snapshot(),before)

    def test_strict_raw_json_and_byte_boundary(self):
        for raw in (b"{}",b"[]",b"{",b'{"schema_version":1,"schema_version":1}',b'{"x":NaN}',b'{"x":Infinity}',
                    b'{"x":-0}',b'{"x":1.1}',b'{"x":1E1}',b'{"x":12345678901234}',
                    b"\xef\xbb\xbf{}",b"\xff",b"["*3000+b"]"*3000,b" "*(262145)):
            self.path.write_bytes(raw);self.invalid(self.call())
        self.save();raw=self.path.read_bytes();self.path.write_bytes(raw+b" "*(262144-len(raw)))
        self.report(self.call())
        self.path.write_bytes(self.path.read_bytes()+b" ");self.invalid(self.call())

    def test_explicit_regular_file_path_and_options(self):
        for p in (self.root,self.root/"PRIVATE_PATH missing.json",""):
            self.invalid(self.call(path=p))
        for extra in (("--input",str(self.path)),("--output","json"),("--out","json"),("--unknown","PRIVATE_VALUE")):
            self.invalid(self.call(extra=extra))
        alias=self.root/"PRIVATE_PATH alias.json"
        try:alias.symlink_to(self.path)
        except (OSError,NotImplementedError):return
        self.invalid(self.call(path=alias))

    @unittest.skipUnless(hasattr(os,"mkfifo"),"FIFO unavailable")
    def test_fifo_refused_without_wait(self):
        p=self.root/"PRIVATE_PATH fifo";os.mkfifo(p);self.invalid(self.call(path=p))

    def test_explicit_one_bounded_read_no_other_input_network_or_write(self):
        (self.root/"UNSELECTED_PRIVATE").write_bytes(b"not selected")
        before=self.snapshot()
        code=r"""
import json,os,runpy,sys
script,inp,root=sys.argv[1:4];key=lambda p:os.path.normcase(os.path.abspath(os.fsdecode(p)))
selected=key(inp);scope=key(root);opens=[];reads=[];closed=[];orig=os.fdopen
class Wrapped:
 def __init__(self,s):self.s=s
 def __enter__(self):self.s.__enter__();return self
 def __exit__(self,*a):self.s.__exit__(*a);closed.append(self.s.closed)
 def fileno(self):return self.s.fileno()
 def read(self,n):
  b=self.s.read(n);reads.append([n,len(b)]);return b
def fdopen(fd,*a,**kw):return Wrapped(orig(fd,*a,**kw))
os.fdopen=fdopen
def hook(event,args):
 if event in ("socket.__new__","socket.connect","socket.getaddrinfo","subprocess.Popen"):
  raise RuntimeError("unexpected external action")
 if event in ("os.listdir","os.scandir","os.remove","os.rename","os.mkdir","os.rmdir") and isinstance(args[0],(str,bytes)):
  p=key(args[0])
  if p==scope or p.startswith(scope+os.sep):raise RuntimeError("unexpected filesystem operation")
 if event=="open" and isinstance(args[0],(str,bytes)):
  p=key(args[0])
  if p==scope or p.startswith(scope+os.sep):
   if p!=selected or args[2]&(os.O_WRONLY|os.O_RDWR|os.O_CREAT):raise RuntimeError("unexpected file access")
   opens.append(p)
sys.addaudithook(hook);sys.argv=[script,"--input",inp,"--output","json"]
try:runpy.run_path(script,run_name="__main__")
except SystemExit:
 print(json.dumps({"opens":opens,"reads":reads,"closed":closed}),file=sys.stderr)
 raise
"""
        p=subprocess.run([sys.executable,"-B","-c",code,str(SCRIPT),str(self.path),str(self.root)],
                         cwd=ROOT,capture_output=True,timeout=30)
        self.assertEqual(p.returncode,1,p.stderr)
        self.assertEqual(p.stdout,self.call().stdout)
        self.assertEqual(json.loads(p.stderr),{"opens":[os.path.normcase(os.path.abspath(self.path))],
                          "reads":[[262145,self.path.stat().st_size]],"closed":[True]})
        self.assertEqual(self.snapshot(),before)

    def test_closed_stdout_no_traceback(self):
        r,w=os.pipe();os.close(r)
        with os.fdopen(w,"wb",buffering=0) as sink:
            p=subprocess.run([sys.executable,"-B",str(SCRIPT),"--input",str(self.path),"--output","json"],
                             cwd=ROOT,stdout=sink,stderr=subprocess.PIPE,timeout=30)
        self.assertEqual(p.returncode,2)
        self.assertIn(b"unable to write report",p.stderr)
        self.assertNotIn(b"Traceback",p.stderr)
        self.assertNotIn(b"Exception ignored",p.stderr)


if __name__=="__main__":
    unittest.main()
