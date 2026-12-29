"""Actual anonymous aggregate FAQ planner CLI; synthetic-only test data."""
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
SKILL = ROOT / "skills/launch-ops-support"
SCRIPT = SKILL / "scripts/plan_support_faq.py"
REVIEW = SKILL / "assets/support-faq-input.json"
NO_REVIEW = SKILL / "assets/support-faq-no-review.json"
CATEGORIES = ("accessibility", "account-access", "bug-other", "data-loss", "feature-howto",
              "game-progress", "other", "performance", "privacy-request", "purchase-billing",
              "startup-crash", "sync")
MANUAL = {"purchase-billing", "account-access", "privacy-request", "data-loss"}
FAQ_REASONS = {"unknown": "faq_status_unknown", "missing": "faq_draft_needed",
               "draft": "faq_draft_review_needed"}
QUESTIONS = {
    "accessibility": "어느 화면이나 상호작용에 접근하기 어렵나요?",
    "account-access": "계정 접속 과정 중 어느 단계에서 문제가 있나요?",
    "bug-other": "다른 동작 오류가 어느 단계에서 발생하나요?",
    "data-loss": "기록이나 저장 데이터가 보이지 않나요?",
    "feature-howto": "사용하려는 기능을 찾거나 진행하는 데 도움이 필요하신가요?",
    "game-progress": "게임 진행 또는 보상 표시가 예상과 다른가요?",
    "other": "어떤 이용 과정에 안내가 필요한가요?",
    "performance": "어느 화면이나 동작에서 사용이 느리게 느껴지나요?",
    "privacy-request": "개인정보 관련 공식 문의 경로 안내가 필요하신가요?",
    "purchase-billing": "구매 후 표시, 결제 또는 복원 안내가 필요하신가요?",
    "startup-crash": "앱이 시작되지 않거나 화면이 갑자기 종료되나요?",
    "sync": "기록의 동기화 또는 오프라인 상태가 예상과 다른가요?",
}


class SupportFAQPlanning(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(prefix="kindie support ")
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)
        self.path=self.root/"PRIVATE_PATH input.json"
        self.doc=json.loads(REVIEW.read_text(encoding="utf-8"))
        self.save()

    def save(self,value=None):
        self.path.write_text(json.dumps(self.doc if value is None else value,ensure_ascii=True),
                             encoding="utf-8")

    def call(self,output="json",path=None,extra=(),env=None):
        args=[sys.executable,"-B",str(SCRIPT),"--input",str(self.path if path is None else path)]
        if output is not None:args+=["--output",output]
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
        for token in (b"PRIVATE_PATH",b"PRIVATE_VALUE",b"Traceback"):self.assertNotIn(token,result.stderr)

    def report(self,result,doc=None):
        src=self.doc if doc is None else doc
        rows=[]
        for row in sorted(src["rows"],key=lambda x:x["category"]):
            reasons=[]
            if row["inquiry_count"]>0 and row["faq_state"]!="published":
                reasons.append(FAQ_REASONS[row["faq_state"]])
            if row["unresolved_count"]>0:reasons.append("unresolved_intake_review")
            rows.append({**row,"manual_sensitive_route":row["category"] in MANUAL,"review_reasons":reasons})
        queued=sorted([row for row in rows if row["review_reasons"]],
                      key=lambda row:(-row["unresolved_count"],-row["inquiry_count"],row["category"]))
        absent=[k for k in CATEGORIES if k not in {x["category"]for x in rows}]
        inquiries=sum(x["inquiry_count"]for x in rows)
        status=("no_records" if not rows else "no_observed_inquiries" if inquiries==0
                else "review_required" if queued else "no_declared_review_items")
        self.assertEqual(result.returncode,0 if status=="no_declared_review_items" else 1,result.stderr)
        self.assertEqual(result.stderr,b"")
        self.assertTrue(result.stdout.endswith(b"\n"))
        self.assertNotIn(b"\r",result.stdout)
        self.assertNotIn(b"PRIVATE_PATH",result.stdout)
        report=json.loads(result.stdout)
        self.assertEqual(set(report),{"schema_version","scope","status","data_verified","publication_approved",
                                     "external_actions_performed","release","window","summary","provided_categories",
                                     "unreported_categories","review_queue"})
        self.assertEqual(report["schema_version"],1)
        self.assertEqual(report["scope"],"local_declared_support_faq_planning")
        self.assertEqual(report["status"],status)
        for key in ("data_verified","publication_approved","external_actions_performed"):
            self.assertIs(report[key],False)
        self.assertEqual(report["release"],src["release"])
        self.assertEqual(report["window"],src["window"])
        self.assertEqual(report["summary"],{"supported_categories":12,"provided_categories":len(rows),
                         "unreported_categories":len(absent),
                         "categories_with_observed_inquiries":sum(x["inquiry_count"]>0 for x in rows),
                         "provided_inquiries":inquiries,"provided_unresolved":sum(x["unresolved_count"]for x in rows),
                         "review_queue_items":len(queued)})
        self.assertEqual(report["provided_categories"],rows)
        self.assertEqual(report["unreported_categories"],absent)
        self.assertEqual(len(report["review_queue"]),len(queued))
        for actual,expected in zip(report["review_queue"],queued):
            self.assertEqual({k:v for k,v in actual.items()if k!="internal_intake_outline"},expected)
            outline=actual["internal_intake_outline"]
            self.assertEqual(set(outline),{"question_ko","minimum_non_sensitive_context_ko","verify_before_answer_ko",
                                          "do_not_collect_or_execute_ko"})
            self.assertEqual(outline["question_ko"],QUESTIONS[actual["category"]])
            for key in ("minimum_non_sensitive_context_ko","verify_before_answer_ko","do_not_collect_or_execute_ko"):
                self.assertTrue(outline[key]);self.assertTrue(all(type(x)is str and x.strip() for x in outline[key]))
            safety=" ".join(outline["do_not_collect_or_execute_ko"])
            for token in ("비밀번호","OTP","거래 ID","개인 식별정보","환불","복구","삭제","고객 메시지"):
                self.assertIn(token,safety)
        return report

    def test_documented_review_queue_exact_and_input_unchanged(self):
        before=self.snapshot();r=self.report(self.call())
        self.assertEqual(r["summary"],{"supported_categories":12,"provided_categories":7,"unreported_categories":5,
                         "categories_with_observed_inquiries":6,"provided_inquiries":40,"provided_unresolved":13,
                         "review_queue_items":5})
        self.assertEqual([x["category"]for x in r["review_queue"]],
                         ["game-progress","startup-crash","purchase-billing","privacy-request","data-loss"])
        self.assertEqual([x["review_reasons"]for x in r["review_queue"]],
                         [["unresolved_intake_review"],["faq_draft_needed","unresolved_intake_review"],
                          ["faq_status_unknown","unresolved_intake_review"],["faq_draft_review_needed","unresolved_intake_review"],
                          ["faq_draft_review_needed"]])
        self.assertEqual(r["unreported_categories"],["account-access","bug-other","other","performance","sync"])
        self.assertEqual(self.snapshot(),before)

    def test_no_review_partial_coverage_not_support_completion(self):
        self.doc=json.loads(NO_REVIEW.read_text(encoding="utf-8"));self.save()
        r=self.report(self.call())
        self.assertEqual(r["status"],"no_declared_review_items")
        self.assertEqual(r["summary"]["provided_inquiries"],5)
        self.assertEqual(r["unreported_categories"],[k for k in CATEGORIES if k not in ("feature-howto","startup-crash")])
        self.assertFalse(r["review_queue"])
        self.assertIs(r["data_verified"],False);self.assertIs(r["publication_approved"],False)

    def test_empty_and_zero_observations_distinguished(self):
        self.doc["rows"]=[];self.save()
        r=self.report(self.call())
        self.assertEqual(r["status"],"no_records")
        self.assertEqual(r["unreported_categories"],list(CATEGORIES))
        self.doc["rows"]=[{"category":"account-access","inquiry_count":0,"unresolved_count":0,"faq_state":"unknown"}]
        self.save();r=self.report(self.call())
        self.assertEqual(r["status"],"no_observed_inquiries")
        self.assertEqual(len(r["unreported_categories"]),11)
        self.assertFalse(r["review_queue"])
        self.assertTrue(r["provided_categories"][0]["manual_sensitive_route"])

    def test_all_faq_states_with_observed_unresolved_and_zero(self):
        for count,unresolved,state in ((0,0,"missing"),(1,0,"unknown"),(2,0,"missing"),(3,0,"draft"),
                                       (4,0,"published"),(5,2,"published"),(6,3,"draft")):
            self.doc["rows"]=[{"category":k,"inquiry_count":count,"unresolved_count":unresolved,"faq_state":state}
                              for k in CATEGORIES]
            self.save();r=self.report(self.call())
            self.assertEqual(len(r["review_queue"]),12 if count and (unresolved or state!="published") else 0)
            self.assertEqual(r["unreported_categories"],[])

    def test_all_outlines_and_manual_boundary_are_fixed(self):
        self.doc["rows"]=[{"category":k,"inquiry_count":3,"unresolved_count":1,"faq_state":"draft"}
                          for k in CATEGORIES]
        self.save();r=self.report(self.call())
        self.assertEqual([x["category"]for x in r["review_queue"]],list(CATEGORIES))
        self.assertEqual({x["category"]for x in r["review_queue"]if x["manual_sensitive_route"]},MANUAL)
        boundaries={x["category"]:" ".join(x["internal_intake_outline"]["verify_before_answer_ko"])
                    for x in r["review_queue"]}
        self.assertIn("환불 승인",boundaries["purchase-billing"])
        self.assertIn("계정 우회",boundaries["account-access"])
        self.assertIn("삭제",boundaries["privacy-request"])
        self.assertIn("별도 승인",boundaries["data-loss"])

    def test_sort_is_counts_only_not_sensitive_or_urgency(self):
        self.doc["rows"]=[
            {"category":"privacy-request","inquiry_count":10,"unresolved_count":1,"faq_state":"published"},
            {"category":"sync","inquiry_count":3,"unresolved_count":2,"faq_state":"published"},
            {"category":"startup-crash","inquiry_count":7,"unresolved_count":2,"faq_state":"missing"},
            {"category":"account-access","inquiry_count":7,"unresolved_count":2,"faq_state":"missing"},
            {"category":"other","inquiry_count":20,"unresolved_count":0,"faq_state":"draft"}]
        self.save();r=self.report(self.call())
        self.assertEqual([x["category"]for x in r["review_queue"]],
                         ["account-access","startup-crash","sync","privacy-request","other"])

    def test_order_determinism_and_default_utf8_text(self):
        before=self.call().stdout
        text=self.call("text",env={"PYTHONIOENCODING":"ascii","PYTHONUTF8":"0"})
        self.assertEqual(text.returncode,1,text.stderr)
        self.assertEqual(self.call(None).stdout,text.stdout)
        out=text.stdout.decode("utf-8")
        self.assertIn("제공 문의 40 | 미해결 13 | 검토 항목 5",out)
        self.assertIn("심각도·긴급성·SLA",out)
        self.assertIn("고객 응답문 아님",out)
        self.assertNotIn("\r",out)
        self.doc=dict(reversed(list(self.doc.items())))
        for key in ("release","window"):self.doc[key]=dict(reversed(list(self.doc[key].items())))
        self.doc["rows"]=[dict(reversed(list(row.items())))for row in reversed(self.doc["rows"])]
        self.save();self.assertEqual(self.call().stdout,before)
        self.assertEqual(self.call("text").stdout,text.stdout)

    def test_max_integer_counts_and_date_windows(self):
        self.doc["release"].update(app="a"*63,target="android",version="999999999.0.999999999")
        self.doc["window"].update(start_date="2028-02-01",end_date="2028-03-02")
        self.doc["rows"]=[{"category":k,"inquiry_count":10**9,"unresolved_count":10**9,"faq_state":"missing"}
                          for k in CATEGORIES]
        self.save();r=self.report(self.call())
        self.assertEqual(r["summary"]["provided_inquiries"],12*10**9)
        self.assertEqual(r["summary"]["provided_unresolved"],12*10**9)
        self.doc["rows"].append(copy.deepcopy(self.doc["rows"][0]));self.save();self.invalid(self.call())
        self.doc["rows"].pop()
        for day in ("1900-01-01","2000-02-29","9999-12-31"):
            self.doc["window"].update(start_date=day,end_date=day);self.save();self.report(self.call())

    def test_seeded_model_varied_counts_states_and_missing(self):
        rng=random.Random(31)
        for i in range(14):
            rows=[]
            for category in rng.sample(list(CATEGORIES),i%13):
                n=rng.choice([0,1,10,10**9,rng.randrange(1,2000)])
                rows.append({"category":category,"inquiry_count":n,"unresolved_count":rng.randrange(n+1),
                             "faq_state":rng.choice(["unknown","missing","draft","published"])})
            rng.shuffle(rows);self.doc["rows"]=rows;self.save();self.report(self.call())

    def test_invalid_schema_release_period_categories_and_counts_atomic(self):
        edits=[
            lambda d:d.update(schema_version=True),lambda d:d.update(schema_version=2),
            lambda d:d.update(PRIVATE_VALUE="PRIVATE_VALUE"),lambda d:d.pop("release"),
            lambda d:d["release"].update(app="PRIVATE_VALUE"),lambda d:d["release"].update(app="a"*64),
            lambda d:d["release"].update(app="1app"),lambda d:d["release"].update(target="windows"),
            lambda d:d["release"].update(version="1.2"),lambda d:d["release"].update(version="01.2.3"),
            lambda d:d["release"].update(version="1000000000.1.0"),
            lambda d:d["release"].update(account="PRIVATE_VALUE"),
            lambda d:d["window"].update(timezone="UTC"),lambda d:d["window"].update(start_date="2027-2-04"),
            lambda d:d["window"].update(start_date="1900-02-29"),lambda d:d["window"].update(start_date="1899-12-31"),
            lambda d:d["window"].update(end_date="2027-01-03"),lambda d:d["window"].update(end_date="2027-02-04"),
            lambda d:d.update(rows={}),lambda d:d["rows"].append(copy.deepcopy(d["rows"][0])),
            lambda d:d["rows"][-1].update(category="PRIVATE_VALUE"),lambda d:d["rows"][-1].update(category="DATA-LOSS"),
            lambda d:d["rows"][-1].update(faq_state="PRIVATE_VALUE"),lambda d:d["rows"][-1].update(faq_state=True),
            lambda d:d["rows"][-1].update(inquiry_count=10**9+1),lambda d:d["rows"][-1].update(inquiry_count=-1),
            lambda d:d["rows"][-1].update(inquiry_count=1.0),lambda d:d["rows"][-1].update(inquiry_count=True),
            lambda d:d["rows"][-1].update(inquiry_count="1"),lambda d:d["rows"][-1].update(unresolved_count=4),
            lambda d:d["rows"][-1].update(unresolved_count=-1),lambda d:d["rows"][-1].update(unresolved_count=True),
            lambda d:d["rows"][-1].update(ticket="PRIVATE_VALUE"),lambda d:d["rows"][-1].pop("faq_state"),
        ]
        for i,edit in enumerate(edits):
            with self.subTest(index=i):
                doc=copy.deepcopy(self.doc);edit(doc);self.save(doc)
                before=self.snapshot();self.invalid(self.call());self.assertEqual(self.snapshot(),before)

    def test_strict_raw_json_and_byte_cap(self):
        for raw in (b"{}",b"[]",b"{",b'{"schema_version":1,"schema_version":1}',b'{"x":NaN}',b'{"x":Infinity}',
                    b'{"x":-0}',b'{"x":1.1}',b'{"x":1E1}',b'{"x":12345678901234}',
                    b"\xef\xbb\xbf{}",b"\xff",b"["*3000+b"]"*3000,b" "*(65537)):
            self.path.write_bytes(raw);self.invalid(self.call())
        self.save();raw=self.path.read_bytes();self.path.write_bytes(raw+b" "*(65536-len(raw)))
        self.report(self.call())
        self.path.write_bytes(self.path.read_bytes()+b" ");self.invalid(self.call())

    def test_explicit_regular_file_path_options_and_link(self):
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

    def test_actual_explicit_single_read_no_other_input_or_external_action(self):
        (self.root/"UNSELECTED_PRIVATE").write_bytes(b"not selected")
        before=self.snapshot()
        code=r"""
import json,os,runpy,sys
script,inp,root=sys.argv[1:4];key=lambda p:os.path.normcase(os.path.abspath(os.fsdecode(p)))
selected=key(inp);scope=key(root);opens=[];reads=[];closes=[];orig=os.fdopen
class Stream:
 def __init__(self,s):self.s=s
 def __enter__(self):self.s.__enter__();return self
 def __exit__(self,*a):self.s.__exit__(*a);closes.append(self.s.closed)
 def fileno(self):return self.s.fileno()
 def read(self,n):
  b=self.s.read(n);reads.append([n,len(b)]);return b
def fdopen(fd,*a,**kw):return Stream(orig(fd,*a,**kw))
os.fdopen=fdopen
def audit(event,args):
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
sys.addaudithook(audit);sys.argv=[script,"--input",inp,"--output","json"]
try:runpy.run_path(script,run_name="__main__")
except SystemExit:
 print(json.dumps({"opens":opens,"reads":reads,"closes":closes}),file=sys.stderr)
 raise
"""
        p=subprocess.run([sys.executable,"-B","-c",code,str(SCRIPT),str(self.path),str(self.root)],
                         cwd=ROOT,capture_output=True,timeout=30)
        self.assertEqual(p.returncode,1,p.stderr)
        self.assertEqual(p.stdout,self.call().stdout)
        self.assertEqual(json.loads(p.stderr),{"opens":[os.path.normcase(os.path.abspath(self.path))],
                         "reads":[[65537,self.path.stat().st_size]],"closes":[True]})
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
