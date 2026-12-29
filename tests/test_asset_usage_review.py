"""Actual local declaration-only asset-use review (synthetic data only)."""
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
SKILL = ROOT / "skills/original-imagegen"
SCRIPT = SKILL / "scripts/plan_asset_usage_review.py"
REVIEW = SKILL / "assets/asset-usage-review-input.json"
DECLARED = SKILL / "assets/asset-usage-review-declared.json"
CHANNELS = ("embedded_app", "public_promotion", "source_redistribution")
KINDS = ("audio", "font", "image", "other", "sprite", "video")
ORIGINS = ("original", "generated", "third_party", "unknown")
STATES = ("unreviewed", "recorded_allow", "recorded_deny")
CONDITIONS = ("unknown", "not_required", "outstanding", "recorded_complete")


def model(doc):
    assets, queue = [], []
    per_channel = {c: {"requested": 0, "review_items": 0} for c in CHANNELS}
    for asset in sorted(doc["assets"], key=lambda a: a["id"]):
        uses = []
        for use in sorted(asset["uses"], key=lambda u: u["channel"]):
            conditions = (
                (asset["origin"] == "unknown", "origin_unknown"),
                (asset["source_ref"] is None, "source_reference_missing"),
                (use["review_state"] == "unreviewed", "use_unreviewed"),
                (use["review_state"] == "recorded_deny", "use_declared_denied"),
                (use["condition_state"] == "unknown", "conditions_unknown"),
                (use["condition_state"] == "outstanding", "conditions_outstanding"),
                (use["evidence_ref"] is None, "use_evidence_missing"),
            )
            row = {key: use[key] for key in ("channel", "review_state", "condition_state")}
            row.update(evidence_reference_declared=use["evidence_ref"] is not None,
                       review_reasons=[code for cond, code in conditions if cond])
            uses.append(row)
            c = per_channel[use["channel"]]
            c["requested"] += 1
            if row["review_reasons"]:
                c["review_items"] += 1
                queue.append({"asset_id": asset["id"], "media_kind": asset["media_kind"],
                              "origin": asset["origin"], **row})
        assets.append({"asset_id": asset["id"], "media_kind": asset["media_kind"],
                       "origin": asset["origin"], "source_reference_declared": asset["source_ref"] is not None,
                       "requested_uses": uses,
                       "unrequested_channels": sorted(set(CHANNELS) - {u["channel"] for u in uses})})
    summary = {"provided_assets": len(assets),
               "requested_uses": sum(len(a["requested_uses"]) for a in assets),
               "review_queue_items": len(queue), "assets_with_review_items": len({x["asset_id"] for x in queue}),
               "per_channel": per_channel}
    return assets, queue, summary


def random_doc(rng, basis, n):
    doc = copy.deepcopy(basis)
    doc["assets"] = []
    for i in range(n):
        doc["assets"].append({
            "id": f"asset-{i}", "media_kind": rng.choice(KINDS), "origin": rng.choice(ORIGINS),
            "source_ref": rng.choice((None, "source-999991")),
            "uses": [{"channel": channel, "review_state": rng.choice(STATES),
                      "condition_state": rng.choice(CONDITIONS),
                      "evidence_ref": rng.choice((None, "evidence-999992"))}
                     for channel in rng.sample(CHANNELS, rng.randint(1, 3))],
        })
    rng.shuffle(doc["assets"])
    return doc


class AssetUsageReview(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="asset declaration ")
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.path = self.root / "PRIVATE_PATH.json"
        self.doc = json.loads(REVIEW.read_text(encoding="utf-8"))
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
        return sorted((p.name, p.lstat().st_mode, p.lstat().st_mtime_ns, p.lstat().st_size,
                       hashlib.sha256(p.read_bytes()).hexdigest() if p.is_file() and not p.is_symlink() else None)
                      for p in self.root.iterdir())

    def invalid(self, p):
        self.assertEqual(p.returncode, 2, p.stderr)
        self.assertEqual(p.stdout, b"")
        self.assertTrue(p.stderr)
        for token in (b"PRIVATE_PATH", b"PRIVATE_VALUE", b"Traceback"):
            self.assertNotIn(token, p.stderr)

    def check_report(self, p, doc=None):
        doc = self.doc if doc is None else doc
        assets, queue, summary = model(doc)
        status = "no_records" if not assets else "review_required" if queue else "no_declared_review_items"
        self.assertEqual(p.returncode, 0 if status == "no_declared_review_items" else 1, p.stderr)
        self.assertEqual(p.stderr, b"")
        self.assertTrue(p.stdout.endswith(b"\n"))
        self.assertNotIn(b"\r", p.stdout)
        for ref in (b"source-999991", b"evidence-999992", b"PRIVATE_PATH"):
            self.assertNotIn(ref, p.stdout)
        r = json.loads(p.stdout)
        self.assertEqual(set(r), {"schema_version", "scope", "status", "data_verified", "rights_verified",
                                 "publication_approved", "external_actions_performed", "release", "summary",
                                 "assets", "review_queue"})
        self.assertEqual(r["schema_version"], 1)
        self.assertEqual(r["scope"], "local_declared_asset_use_review")
        self.assertEqual(r["release"], doc["release"])
        self.assertEqual(r["status"], status)
        for k in ("data_verified", "rights_verified", "publication_approved", "external_actions_performed"):
            self.assertIs(r[k], False)
        self.assertEqual(r["summary"], summary)
        self.assertEqual(r["assets"], assets)
        self.assertEqual([{k:v for k,v in q.items() if k != "internal_review_ko"} for q in r["review_queue"]], queue)
        for row in r["review_queue"]:
            outline = row["internal_review_ko"]
            self.assertEqual(len(outline), 1 + len(row["review_reasons"]))
            self.assertTrue(all(isinstance(x, str) and any("가" <= c <= "힣" for c in x) for x in outline))
        return r

    def test_documented_examples_and_input_invariance(self):
        for fixture, code, expected in ((REVIEW, 1, (3, 5, 4)), (DECLARED, 0, (1, 2, 0))):
            before = (fixture.stat().st_mtime_ns, hashlib.sha256(fixture.read_bytes()).hexdigest())
            doc = json.loads(fixture.read_text(encoding="utf-8"))
            p = self.call(path=fixture)
            r = self.check_report(p, doc)
            self.assertEqual(p.returncode, code)
            self.assertEqual(tuple(r["summary"][k] for k in ("provided_assets", "requested_uses", "review_queue_items")), expected)
            text, default = self.call("text", fixture), self.call(None, fixture)
            self.assertEqual((text.returncode, text.stdout, text.stderr), (default.returncode, default.stdout, default.stderr))
            self.assertEqual(text.returncode, code)
            self.assertIn("공개/출시 승인".encode(), text.stdout)
            self.assertEqual((fixture.stat().st_mtime_ns, hashlib.sha256(fixture.read_bytes()).hexdigest()), before)

    def test_no_cross_channel_carryover_and_no_token_echo(self):
        r = self.check_report(self.call())
        first = r["assets"][0]
        self.assertEqual(first["requested_uses"][0]["review_reasons"], [])
        self.assertEqual([q["channel"] for q in r["review_queue"] if q["asset_id"] == "asset-1"],
                         ["public_promotion", "source_redistribution"])
        self.assertEqual(r["assets"][1]["unrequested_channels"], ["public_promotion", "source_redistribution"])
        self.assertIn("use_declared_denied", r["review_queue"][1]["review_reasons"])
        for fmt in ("text", "json"):
            p = self.call(fmt)
            for token in (b"source-1", b"source-2", b"evidence-1", b"evidence-2", b"evidence-3"):
                self.assertNotIn(token, p.stdout+p.stderr)

    def test_empty_not_clean(self):
        self.doc["assets"] = []
        self.save()
        r = self.check_report(self.call())
        self.assertEqual(r["status"], "no_records")
        self.assertIn("검토할 선언 근거 없음".encode(), self.call("text").stdout)

    def test_each_condition_independent_even_if_different_states(self):
        base = json.loads(DECLARED.read_text(encoding="utf8"))
        a = base["assets"][0]
        a["uses"] = a["uses"][:1]
        cases = [
            ("origin", "unknown", "origin_unknown"), ("source_ref", None, "source_reference_missing"),
            ("review_state", "unreviewed", "use_unreviewed"), ("review_state", "recorded_deny", "use_declared_denied"),
            ("condition_state", "unknown", "conditions_unknown"),
            ("condition_state", "outstanding", "conditions_outstanding"), ("evidence_ref", None, "use_evidence_missing"),
        ]
        for field, value, reason in cases:
            doc = copy.deepcopy(base)
            a = doc["assets"][0]
            target = a if field in a else a["uses"][0]
            target[field] = value
            self.save(doc)
            r = self.check_report(self.call(), doc)
            self.assertEqual(r["review_queue"][0]["review_reasons"], [reason])

    def test_random_models_and_order_exact(self):
        rng = random.Random(1823)
        for n in (1, 3, 4, 7, 9, 12, 20):
            doc = random_doc(rng, self.doc, n)
            self.save(doc); p = self.call(); self.check_report(p, doc)
            doc["assets"].reverse()
            for a in doc["assets"]: a["uses"].reverse()
            self.save(doc); q = self.call()
            self.assertEqual((p.returncode,p.stdout,p.stderr),(q.returncode,q.stdout,q.stderr))
        self.assertEqual(self.call("text").stdout, self.call(None).stdout)

    def test_max_assets_channels_and_opaque_number_tokens(self):
        doc = random_doc(random.Random(1), self.doc, 256)
        for i, a in enumerate(doc["assets"]):
            a["uses"] = [{"channel": c, "review_state": "recorded_allow",
                          "condition_state": "not_required", "evidence_ref": "evidence-0"} for c in CHANNELS]
            a["id"] = f"asset-{i:06d}"
        self.save(doc); r = self.check_report(self.call(), doc)
        self.assertEqual(r["summary"]["requested_uses"], 768)
        doc["assets"].append(copy.deepcopy(doc["assets"][0])); self.save(doc); self.invalid(self.call())
        doc["assets"] = doc["assets"][:1]
        a = copy.deepcopy(doc["assets"][0]); a["id"] = "asset-0"; doc["assets"].append(a)
        self.save(doc); self.check_report(self.call(),doc)

    def test_schema_strict_fields_types_enums_late_invalid_atomic(self):
        cases = []
        for path, value in [
            (("schema_version",), True), (("schema_version",), "1"), (("release","app"), "PRIVATE_VALUE"),
            (("release","app"), "x"*64), (("release","target"), "web"), (("release","version"), "01.0.0"),
            (("release","version"), "0.1.2345678901"), (("assets",), None),
            (("assets",2,"id"), "asset-1000000"), (("assets",2,"id"), "asset-1"),
            (("assets",2,"media_kind"), "PRIVATE_VALUE"), (("assets",2,"origin"), True),
            (("assets",2,"source_ref"), "PRIVATE_VALUE"), (("assets",2,"source_ref"), "source-１２"),
            (("assets",2,"uses"), []), (("assets",2,"uses",0,"channel"), "commercial"),
            (("assets",2,"uses",0,"review_state"), "approved"),
            (("assets",2,"uses",0,"condition_state"), False),
            (("assets",2,"uses",0,"evidence_ref"), "https://PRIVATE_VALUE"),
        ]:
            doc=copy.deepcopy(self.doc); cur=doc
            for k in path[:-1]:cur=cur[k]
            cur[path[-1]]=value; cases.append(doc)
        for path in ((), ("release",), ("assets",2), ("assets",2,"uses",0)):
            doc=copy.deepcopy(self.doc); cur=doc
            for k in path:cur=cur[k]
            cur["PRIVATE_VALUE"]="PRIVATE_VALUE"; cases.append(doc)
            doc=copy.deepcopy(self.doc); cur=doc
            for k in path:cur=cur[k]
            del cur[next(iter(cur))]; cases.append(doc)
        doc=copy.deepcopy(self.doc);doc["assets"][0]["uses"].append(copy.deepcopy(doc["assets"][0]["uses"][0]));cases.append(doc)
        doc=copy.deepcopy(self.doc);doc["assets"][0]["uses"][1]["channel"]="embedded_app";cases.append(doc)
        for doc in cases:
            self.save(doc); before=self.snapshot()
            for fmt in ("json","text"): self.invalid(self.call(fmt))
            self.assertEqual(self.snapshot(),before)

    def test_malformed_json_and_exact_cap(self):
        for raw in (b"", b"[]", b"\xef\xbb\xbf{}", b"\xff", b"{"*1500,
                    b'{"schema_version":1,"schema_version":1}',
                    b'{"schema_version":1.0}', b'{"schema_version":NaN}',
                    b'{"schema_version":-1}', b'{"schema_version":1e0}',
                    b'{"schema_version":' + b"1"*5000 + b"}"):
            self.path.write_bytes(raw); self.invalid(self.call())
        self.save(); raw=self.path.read_bytes(); self.path.write_bytes(raw+b" "*(262144-len(raw)))
        self.check_report(self.call())
        self.path.write_bytes(self.path.read_bytes()+b" ");self.invalid(self.call())

    def test_explicit_regular_path_options_and_symlink(self):
        for path in (self.root, self.root/"PRIVATE_PATH absent", ""):
            self.invalid(self.call(path=path))
        for extra in (("--input",str(self.path)),("--output","text"),("--out","json"),
                      ("--unknown","PRIVATE_VALUE")):
            self.invalid(self.call(extra=extra))
        alias=self.root/"PRIVATE_PATH link"
        try: alias.symlink_to(self.path)
        except (OSError, NotImplementedError): return
        self.invalid(self.call(path=alias))

    @unittest.skipUnless(hasattr(os,"mkfifo"),"FIFO unavailable")
    def test_fifo_no_wait(self):
        p=self.root/"PRIVATE_PATH fifo";os.mkfifo(p);self.invalid(self.call(path=p))

    def test_stdout_utf8_even_ascii_locale(self):
        for fmt in ("json","text"):
            p=self.call(fmt)
            q=self.call(fmt,env={"PYTHONIOENCODING":"ascii","PYTHONUTF8":"0"})
            self.assertEqual((p.returncode,p.stdout,p.stderr),(q.returncode,q.stdout,q.stderr))
            q.stdout.decode("utf-8","strict")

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
                         "reads":[[262145,self.path.stat().st_size]],"closes":[True]})
        self.assertEqual(self.snapshot(),before)

    def test_closed_stdout_no_traceback(self):
        r,w=os.pipe();os.close(r)
        with os.fdopen(w,"wb",buffering=0) as sink:
            p=subprocess.run([sys.executable,"-B",str(SCRIPT),"--input",str(self.path),"--output","json"],
                             cwd=ROOT,stdout=sink,stderr=subprocess.PIPE,timeout=30)
        self.assertEqual(p.returncode,2)
        self.assertIn(b"unable to write report",p.stderr)
        for forbidden in (b"Traceback",b"Exception ignored"):self.assertNotIn(forbidden,p.stderr)


if __name__ == "__main__":
    unittest.main()
