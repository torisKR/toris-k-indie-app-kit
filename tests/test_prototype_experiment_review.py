"""Actual declared prototype-task comparison; synthetic data and rational oracle."""
import copy
from decimal import Decimal, localcontext, ROUND_HALF_UP
from fractions import Fraction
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
SKILL = ROOT / "skills/validation-growth-strategy"
SCRIPT = SKILL / "scripts/review_prototype_experiment.py"
FIXTURES = {key: SKILL / "assets" / f"prototype-experiment-{key}.json"
            for key in ("met", "unmet", "insufficient")}
GROUPS = ("baseline", "candidate")


def display(n, d):
    with localcontext() as ctx:
        ctx.prec = 70
        shown = (Decimal(n) * 100 / Decimal(d)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        return format(abs(shown) if shown == 0 else shown, ".2f")


def row(attempts, completed, errors):
    return {"attempts": attempts, "completed_attempts": completed, "error_signal_attempts": errors}


class PrototypeExperimentReview(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="synthetic prototype observation ")
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.path = self.root / "PRIVATE_PATH.json"
        self.doc = json.loads(FIXTURES["met"].read_text(encoding="utf8"))
        self.save()

    def save(self, doc=None):
        self.path.write_bytes(json.dumps(self.doc if doc is None else doc, ensure_ascii=True).encode("ascii"))

    def call(self, fmt="json", path=None, extra=(), env=None):
        args = [sys.executable, "-B", str(SCRIPT), "--input", str(self.path if path is None else path)]
        if fmt is not None:
            args += ["--output", fmt]
        return subprocess.run([*args, *extra], cwd=ROOT, capture_output=True,
                              env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1", **(env or {})}, timeout=30)

    def snapshot(self):
        return sorted((p.name, p.lstat().st_mode, p.lstat().st_size, p.lstat().st_mtime_ns,
                       hashlib.sha256(p.read_bytes()).hexdigest() if p.is_file() and not p.is_symlink() else None)
                      for p in self.root.iterdir())

    def invalid(self, p):
        self.assertEqual(p.returncode, 2, p.stderr)
        self.assertEqual(p.stdout, b"")
        self.assertTrue(p.stderr)
        for token in (b"PRIVATE_PATH", b"PRIVATE_VALUE", b"Traceback"):
            self.assertNotIn(token, p.stderr)

    def ratio_check(self, result, n, d, key):
        if not d:
            self.assertIsNone(result)
        else:
            self.assertEqual(result, {"numerator": str(n), "denominator": str(d), key: display(n, d)})

    def report(self, p, doc=None):
        doc = self.doc if doc is None else doc
        self.assertEqual(p.stderr,b"")
        self.assertTrue(p.stdout.endswith(b"\n"));self.assertNotIn(b"\r",p.stdout)
        self.assertNotIn(b"PRIVATE_PATH",p.stdout)
        r=json.loads(p.stdout)
        self.assertEqual(set(r), {"schema_version","scope","status","data_verified","experiment_design_verified",
                                 "release_approved","external_actions_performed","experiment","window","plan",
                                 "groups","completion_delta","criteria"})
        self.assertEqual(r["schema_version"],1)
        self.assertEqual(r["scope"],"local_declared_prototype_task_review")
        for k in ("data_verified","experiment_design_verified","release_approved","external_actions_performed"):
            self.assertIs(r[k],False)
        for k in ("experiment","window","plan"):self.assertEqual(r[k],doc[k])
        plan=doc["plan"];criteria={}
        for g in GROUPS:
            obs=doc["observations"][g];out=r["groups"][g]
            self.assertEqual(out["counts"],obs)
            state=("missing" if obs is None else "zero_attempts" if not obs["attempts"] else
                   "below_minimum" if obs["attempts"]<plan["min_attempts_each"] else "meets_minimum")
            self.assertEqual(out["observation_status"],state)
            criteria[g+"_min_attempts"]="met" if state=="meets_minimum" else "insufficient"
            for metric,field in (("completion_rate","completed_attempts"),("error_signal_rate","error_signal_attempts")):
                if obs is None:self.assertIsNone(out[metric])
                else:self.ratio_check(out[metric],obs[field],obs["attempts"],"display_percent")
        old,new=(doc["observations"][g] for g in GROUPS)
        if old is None or new is None:self.assertIsNone(r["completion_delta"])
        else:
            n=new["completed_attempts"]*old["attempts"]-old["completed_attempts"]*new["attempts"]
            d=old["attempts"]*new["attempts"]
            self.ratio_check(r["completion_delta"],n,d,"display_percentage_points")
        enough=all(v=="met" for v in criteria.values())
        if enough:
            b=Fraction(old["completed_attempts"],old["attempts"])
            c=Fraction(new["completed_attempts"],new["attempts"])
            e=Fraction(new["error_signal_attempts"],new["attempts"])
            for key,flag in (("candidate_completion_min",c>=Fraction(plan["min_candidate_completion_bp"],10000)),
                             ("completion_delta_min",c-b>=Fraction(plan["min_completion_delta_bp"],10000)),
                             ("candidate_error_max",e<=Fraction(plan["max_candidate_error_bp"],10000))):
                criteria[key]="met" if flag else "unmet"
        else:
            for key in ("candidate_completion_min","completion_delta_min","candidate_error_max"):
                criteria[key]="not_evaluated"
        self.assertEqual(r["criteria"],criteria)
        status=("insufficient_observations" if not enough else
                "declared_criteria_met" if all(v=="met" for v in criteria.values()) else "declared_criteria_unmet")
        self.assertEqual(r["status"],status)
        self.assertEqual(p.returncode,0 if status=="declared_criteria_met" else 1)
        return r

    def test_documented_actual_samples_and_default_format(self):
        for key,code in (("met",0),("unmet",1),("insufficient",1)):
            path=FIXTURES[key]
            before=(path.stat().st_mtime_ns,hashlib.sha256(path.read_bytes()).hexdigest())
            doc=json.loads(path.read_text(encoding="utf8"));p=self.call(path=path);r=self.report(p,doc)
            self.assertEqual(p.returncode,code)
            text,default=self.call("text",path),self.call(None,path)
            self.assertEqual((text.returncode,text.stdout,text.stderr),(default.returncode,default.stdout,default.stderr))
            self.assertIn("통계적 유의성".encode(),text.stdout)
            self.assertEqual(before,(path.stat().st_mtime_ns,hashlib.sha256(path.read_bytes()).hexdigest()))
            if key=="met":self.assertEqual(r["completion_delta"]["display_percentage_points"],"10.00")
            if key=="unmet":self.assertEqual(r["criteria"]["candidate_error_max"],"unmet")
            if key=="insufficient":self.assertEqual(r["groups"]["candidate"]["completion_rate"]["display_percent"],"66.67")

    def test_missing_zero_below_minimum_distinct(self):
        for baseline in (None,row(0,0,0),row(1,1,1),row(50,50,50)):
            for candidate in (None,row(0,0,0),row(2,1,1),row(50,50,50)):
                self.doc["observations"]={"baseline":baseline,"candidate":candidate};self.save()
                self.report(self.call())

    def test_rounded_display_not_decision(self):
        self.doc["plan"].update(min_attempts_each=1,min_candidate_completion_bp=10000,
                               min_completion_delta_bp=10000,max_candidate_error_bp=1)
        self.doc["observations"]={"baseline":row(1000000,0,0),"candidate":row(1000000,999999,101)}
        self.save();r=self.report(self.call())
        self.assertEqual(r["groups"]["candidate"]["completion_rate"]["display_percent"],"100.00")
        self.assertEqual(r["completion_delta"]["display_percentage_points"],"100.00")
        self.assertEqual(r["groups"]["candidate"]["error_signal_rate"]["display_percent"],"0.01")
        self.assertEqual([r["criteria"][k] for k in ("candidate_completion_min","completion_delta_min","candidate_error_max")],
                         ["unmet","unmet","unmet"])

    def test_exact_threshold_equality_and_zero_allow(self):
        self.doc["plan"].update(min_attempts_each=1,min_candidate_completion_bp=3333,
                               min_completion_delta_bp=1,max_candidate_error_bp=5000)
        self.doc["observations"]={"baseline":row(10000,3332,1),"candidate":row(10000,3333,5000)}
        self.save();self.assertEqual(self.report(self.call())["status"],"declared_criteria_met")
        self.doc["plan"].update(min_candidate_completion_bp=0,min_completion_delta_bp=0,max_candidate_error_bp=0)
        self.doc["observations"]={"baseline":row(1,0,0),"candidate":row(1,0,0)}
        self.save();self.assertEqual(self.report(self.call())["status"],"declared_criteria_met")

    def test_negative_delta_round_half_and_no_negative_zero(self):
        self.doc["plan"]["min_attempts_each"]=1
        for n,wanted in ((20000,"-0.01"),(1000000000,"0.00")):
            self.doc["observations"]={"baseline":row(n,1,0),"candidate":row(n,0,0)};self.save()
            r=self.report(self.call());self.assertEqual(r["completion_delta"]["display_percentage_points"],wanted)
            self.assertEqual(r["criteria"]["completion_delta_min"],"unmet")

    def test_large_exact_products_and_overlapping_error_observation(self):
        self.doc["plan"].update(min_attempts_each=1,min_candidate_completion_bp=0,min_completion_delta_bp=0,
                               max_candidate_error_bp=10000)
        self.doc["observations"]={"baseline":row(1000000000,1,1000000000),
                                  "candidate":row(1000000000,1000000000,1000000000)}
        self.save();r=self.report(self.call())
        self.assertEqual(r["completion_delta"]["denominator"],"1000000000000000000")
        self.assertEqual(r["status"],"declared_criteria_met")

    def test_random_rational_model_and_order(self):
        rng=random.Random(127)
        for i in range(24):
            doc=copy.deepcopy(self.doc)
            doc["plan"].update(min_attempts_each=rng.randint(1,10),
                min_candidate_completion_bp=rng.randrange(10001),min_completion_delta_bp=rng.randrange(10001),
                max_candidate_error_bp=rng.randrange(10001))
            for group in GROUPS:
                n=rng.randrange(0,30)
                doc["observations"][group]=None if i%7==0 else row(n,rng.randrange(n+1),rng.randrange(n+1))
            self.save(doc);p=self.call();self.report(p,doc)
            def reverse(x):
                return {k:reverse(v) for k,v in reversed(list(x.items()))} if isinstance(x,dict) else x
            self.save(reverse(doc));q=self.call()
            self.assertEqual((p.returncode,p.stdout,p.stderr),(q.returncode,q.stdout,q.stderr))

    def test_calendar_boundaries_and_declared_time(self):
        self.doc["window"].update(start_date="2000-02-01",end_date="2000-03-02",observed_as_of="2000-03-02")
        self.doc["plan"]["recorded_date"]="2000-01-31";self.save();self.report(self.call())
        for fields in ({"start_date":"2000-02-30"},{"end_date":"2000-03-03"},{"observed_as_of":"2000-03-01"},
                       {"timezone":"UTC"},{"start_date":"1899-01-01"},{"end_date":"2000-01-30"}):
            d=copy.deepcopy(self.doc);d["window"].update(fields);self.save(d);self.invalid(self.call())
        for date in ("2000-02-01","2000-02-02","2000-02-30","PRIVATE_VALUE"):
            d=copy.deepcopy(self.doc);d["plan"]["recorded_date"]=date;self.save(d);self.invalid(self.call())

    def test_invalid_schema_and_counts_late_atomic(self):
        cases=[]
        for path,value in [
            (("schema_version",),True),(("schema_version",),"1"),(("experiment","id"),"PRIVATE_VALUE"),
            (("experiment","app"),"x"*64),(("experiment","target"),"web"),
            (("plan","min_attempts_each"),0),(("plan","min_attempts_each"),1000000001),
            (("plan","min_candidate_completion_bp"),10001),(("plan","min_completion_delta_bp"),False),
            (("plan","max_candidate_error_bp"),"500"),(("observations",),[]),
            (("observations","candidate","attempts"),True),(("observations","candidate","attempts"),1000000001),
            (("observations","candidate","completed_attempts"),101),
            (("observations","candidate","error_signal_attempts"),101),
            (("observations","candidate"),"PRIVATE_VALUE"),
        ]:
            doc=copy.deepcopy(self.doc);cur=doc
            for k in path[:-1]:cur=cur[k]
            cur[path[-1]]=value;cases.append(doc)
        for path in ((),("experiment",),("window",),("plan",),("observations",),("observations","candidate")):
            for add in (True,False):
                doc=copy.deepcopy(self.doc);cur=doc
                for k in path:cur=cur[k]
                if add:cur["PRIVATE_VALUE"]="PRIVATE_VALUE"
                else:del cur[next(iter(cur))]
                cases.append(doc)
        for doc in cases:
            self.save(doc);before=self.snapshot()
            self.invalid(self.call("json"));self.invalid(self.call("text"));self.assertEqual(self.snapshot(),before)

    def test_malformed_json_and_exact_input_cap(self):
        for raw in (b"",b"[]",b"\xef\xbb\xbf{}",b"\xff",b"{"*1500,
                    b'{"schema_version":1,"schema_version":1}',b'{"schema_version":1.0}',
                    b'{"schema_version":NaN}',b'{"schema_version":-1}',b'{"schema_version":1e0}',
                    b'{"schema_version":'+b"1"*5000+b"}"):
            self.path.write_bytes(raw);self.invalid(self.call())
        self.save();raw=self.path.read_bytes();self.path.write_bytes(raw+b" "*(65536-len(raw)));self.report(self.call())
        self.path.write_bytes(self.path.read_bytes()+b" ");self.invalid(self.call())

    def test_explicit_regular_leaf_options_and_link(self):
        for path in (self.root,self.root/"PRIVATE_PATH missing",""):self.invalid(self.call(path=path))
        for extra in (("--input",str(self.path)),("--output","text"),("--out","json"),("--unknown","PRIVATE_VALUE")):
            self.invalid(self.call(extra=extra))
        alias=self.root/"PRIVATE_PATH link"
        try:alias.symlink_to(self.path)
        except (OSError,NotImplementedError):return
        self.invalid(self.call(path=alias))

    @unittest.skipUnless(hasattr(os,"mkfifo"),"FIFO unavailable")
    def test_fifo_no_wait(self):
        p=self.root/"PRIVATE_PATH fifo";os.mkfifo(p);self.invalid(self.call(path=p))

    def test_stdout_utf8_ascii_environment(self):
        for fmt in ("json","text"):
            p=self.call(fmt);q=self.call(fmt,env={"PYTHONIOENCODING":"ascii","PYTHONUTF8":"0"})
            self.assertEqual((p.returncode,p.stdout,p.stderr),(q.returncode,q.stdout,q.stderr))
            q.stdout.decode("utf8","strict")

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
        self.assertEqual(p.returncode,0,p.stderr)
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
