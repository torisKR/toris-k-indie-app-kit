"""Actual byte fingerprint CLI on benign synthetic fixtures, no release work."""
import hashlib
import itertools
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
SCRIPT = SKILL / "scripts/fingerprint_artifact.py"
EXAMPLE = SKILL / "assets/artifact-synthetic.txt"
MIB = 1024 * 1024
EXAMPLE_HASH = "513472840d1385d16b424c1ea11dd1058a721e1aedfc2b217199722008f0cec3"
DECLARED = {
    "app": "orbit-garden", "target": "ios", "version": "0.1.0", "build_id": "12.1",
    "source_commit": "0123456789abcdef0123456789abcdef01234567",
    "recorded_at": "2027-01-04T00:30:00Z",
}


class ArtifactFingerprint(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="kindie artifact ")
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.path = self.root / "PRIVATE_PATH synthetic.txt"
        self.path.write_bytes(EXAMPLE.read_bytes())

    def args(self, path=None, output="json", values=None, extra=()):
        args = ["--artifact", str(self.path if path is None else path)]
        data = {**DECLARED, **(values or {})}
        for key, value in data.items():
            if value is not None:
                args += ["--" + key.replace("_", "-"), value]
        if output is not None:
            args += ["--output", output]
        return [*args, *extra]

    def call(self, path=None, output="json", values=None, extra=(), env=None):
        return subprocess.run([sys.executable, "-B", str(SCRIPT),
                               *self.args(path, output, values, extra)],
                              cwd=ROOT, capture_output=True,
                              env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1", **(env or {})},
                              timeout=30)

    def snap(self):
        return {p.name: (
            p.lstat().st_mode, p.lstat().st_mtime_ns, p.lstat().st_size,
            hashlib.sha256(p.read_bytes()).hexdigest() if p.is_file() and not p.is_symlink() else None)
            for p in self.root.iterdir()}

    def report(self, result, code, status, content, declared=None, cap=512*MIB,
               sha=None, size=None):
        self.assertEqual(result.returncode, code, result.stderr)
        self.assertEqual(result.stderr, b"")
        self.assertTrue(result.stdout.endswith(b"\n"))
        self.assertNotIn(b"\r", result.stdout)
        self.assertNotIn(b"PRIVATE_PATH", result.stdout)
        self.assertNotIn(b"FICTIONAL BYTE SAMPLE", result.stdout)
        digest = hashlib.sha256(content).hexdigest()
        def comparison(actual, expected):
            return {"expected": expected, "status": "not_requested" if expected is None
                    else "match" if expected == actual else "mismatch"}
        doc = json.loads(result.stdout)
        self.assertEqual(doc, {
            "schema_version": 1, "scope": "local_explicit_artifact_byte_fingerprint_draft",
            "status": status, "release_approved": False, "declared_metadata_verified": False,
            "artifact_format_or_signing_verified": False, "external_actions_performed": False,
            "declared": declared or DECLARED, "observed": {"bytes": len(content), "sha256": digest},
            "max_bytes": cap,
            "comparison": {"sha256": comparison(digest, sha), "bytes": comparison(len(content), size)},
        })
        return doc

    def invalid(self, result):
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertEqual(result.stdout, b"")
        self.assertTrue(result.stderr)
        for marker in (b"Traceback", b"PRIVATE_PATH", b"PRIVATE_VALUE", b"FICTIONAL BYTE SAMPLE"):
            self.assertNotIn(marker, result.stderr)

    def test_documented_example_raw_exact_and_unchanged(self):
        content = EXAMPLE.read_bytes()
        self.assertEqual(len(content), 109)
        self.assertEqual(hashlib.sha256(content).hexdigest(), EXAMPLE_HASH)
        self.assertNotIn(b"\n", content)
        before = self.snap()
        actual = self.call(path=EXAMPLE)
        self.report(actual, 0, "fingerprinted", content)
        self.assertEqual(actual.stdout, self.call().stdout)
        matched = self.call(extra=("--expect-bytes", "109", "--expect-sha256", EXAMPLE_HASH))
        self.report(matched, 0, "expected_values_match", content, sha=EXAMPLE_HASH, size=109)
        mismatch = self.call(extra=("--expect-bytes", "108", "--expect-sha256", EXAMPLE_HASH))
        self.report(mismatch, 1, "expected_values_mismatch", content, sha=EXAMPLE_HASH, size=108)
        self.assertEqual(self.snap(), before)

    def test_text_utf8_default_and_no_inferred_metadata(self):
        p = self.call(output="text", env={"PYTHONIOENCODING":"ascii", "PYTHONUTF8":"0"})
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(p.stderr, b"")
        self.assertEqual(self.call(output=None).stdout, p.stdout)
        raw = p.stdout.decode("utf-8")
        self.assertIn("사용자 선언(검증 안 됨)", raw)
        self.assertIn("출시 승인: false.", raw)
        self.assertIn("관측 바이트: 109", raw)
        self.assertIn(EXAMPLE_HASH, raw)
        self.assertNotIn("PRIVATE_PATH", raw)
        self.assertNotIn("FICTIONAL BYTE SAMPLE", raw)
        self.assertNotIn("\r", raw)

    def test_expected_combinations_same_size_different_bytes(self):
        data = EXAMPLE.read_bytes()
        changed = b"X" + data[1:]
        for content in (data, changed):
            self.path.write_bytes(content)
            for sha, size in itertools.product((None, EXAMPLE_HASH, "0"*64), (None, 109, 110)):
                extra = []
                if sha is not None:
                    extra += ["--expect-sha256", sha]
                if size is not None:
                    extra += ["--expect-bytes", str(size)]
                observed_sha = hashlib.sha256(content).hexdigest()
                mismatch = sha is not None and sha != observed_sha or size is not None and size != len(content)
                code = int(mismatch)
                status = ("expected_values_mismatch" if mismatch else
                          "expected_values_match" if extra else "fingerprinted")
                before = self.snap()
                self.report(self.call(extra=extra), code, status, content, sha=sha, size=size)
                self.assertEqual(self.snap(), before)

    def test_binary_stream_real_oracle_and_chunk_edges(self):
        rng = random.Random(22)
        for n in (1, 7, 65536, MIB-1, MIB, MIB+1, 2*MIB+17):
            content = rng.randbytes(n)
            self.path.write_bytes(content)
            before = self.snap()
            self.report(self.call(extra=("--max-bytes", str(n))), 0, "fingerprinted", content, cap=n)
            self.assertEqual(self.snap(), before)
            if n > 1:
                self.invalid(self.call(extra=("--max-bytes", str(n-1))))
                self.assertEqual(self.snap(), before)

    def test_cap_and_expected_size_independent(self):
        data = self.path.read_bytes()
        for cap in (109, 512*MIB, 2048*MIB):
            self.report(self.call(extra=("--max-bytes",str(cap))), 0, "fingerprinted", data, cap=cap)
        self.report(self.call(extra=("--max-bytes","109","--expect-bytes","2147483648")),
                    1, "expected_values_mismatch", data, cap=109, size=2147483648)
        self.path.write_bytes(b"")
        self.invalid(self.call())

    def test_metadata_boundaries_and_unchanged_bytes(self):
        data = self.path.read_bytes()
        for values in (
            {"target":"android","version":"0.0.0","build_id":"0","recorded_at":"1900-01-01T00:00:00Z"},
            {"app":"a"*63,"version":"999999999.999999999.999999999","build_id":"999999999.0.999999999",
             "source_commit":"f"*40,"recorded_at":"9999-12-31T23:59:59Z"},
            {"app":"a-1","target":"ios","version":"12.34.56","build_id":"42",
             "source_commit":"0"*40,"recorded_at":"2028-02-29T10:20:30Z"},
        ):
            self.report(self.call(values=values), 0, "fingerprinted", data, declared={**DECLARED,**values})
        # Same bytes under different declarations are not verified as a build.
        self.assertEqual(self.call(extra=("--expect-sha256",EXAMPLE_HASH)).returncode,0)
        self.assertEqual(self.call(values={"build_id":"15"},extra=("--expect-sha256",EXAMPLE_HASH)).returncode,0)

    def test_invalid_metadata_and_cli_are_atomic(self):
        invalid = {
            "app":["", "A", "a"*64, "a--b", "1app", "PRIVATE_VALUE", "한글"],
            "target":["other", "ANDROID", "", "PRIVATE_VALUE"],
            "version":["", "1.2", "1.2.3.4", "01.2.3", "1.2.3-beta", "1000000000.1.1", "1.2.３", "PRIVATE_VALUE"],
            "build_id":["", "01", "1.2.3.4", "1.2.", "-1", "1e2", "PRIVATE_VALUE", "1 2"],
            "source_commit":["", "f"*39, "f"*41, "F"*40, "g"*40, "PRIVATE_VALUE"],
            "recorded_at":["", "1899-01-01T00:00:00Z", "2027-02-29T00:00:00Z",
                           "2027-01-04T24:00:00Z", "2027-01-04T00:60:00Z",
                           "2027-01-04T00:00:60Z", "2027-01-04T00:00:00+00:00",
                           "2027-01-04T00:00:00.0Z", "2027-1-04T00:00:00Z", "PRIVATE_VALUE"],
        }
        before = self.snap()
        for key, bad in invalid.items():
            for value in bad + [None]:
                with self.subTest(key=key,value=value):
                    self.invalid(self.call(values={key:value}))
                    self.assertEqual(self.snap(), before)
        for extra in (("--artifact", str(self.path)), ("--app","a"), ("--target","ios"),
                      ("--version","1.2.3"), ("--build-id","1"), ("--source-commit","a"*40),
                      ("--recorded-at","2027-01-01T00:00:00Z"), ("--output","json"),
                      ("--max-bytes","1","--max-bytes","2"), ("--expect-sha256",EXAMPLE_HASH,"--expect-sha256",EXAMPLE_HASH),
                      ("--expect-bytes","109","--expect-bytes","109"), ("--out","json"),
                      ("--unknown","PRIVATE_VALUE")):
            self.invalid(self.call(extra=extra))
        self.assertEqual(self.snap(), before)

    def test_strict_positive_ascii_size_and_hash(self):
        for flag in ("--max-bytes","--expect-bytes"):
            for val in ("", "0", "-0", "+1", "-1", "01", "1.0", "1e2", " 1", "1 ", "１", "2147483649",
                        "9999999999999999999999999999", "PRIVATE_VALUE"):
                self.invalid(self.call(extra=(flag,val)))
        for val in ("", "a"*63, "a"*65, "A"*64, "g"*64, " " + "a"*64, "PRIVATE_VALUE"):
            self.invalid(self.call(extra=("--expect-sha256", val)))

    def test_regular_explicit_path_and_link(self):
        for path in (self.root, self.root/"PRIVATE_PATH missing", ""):
            self.invalid(self.call(path=path))
        alias = self.root/"PRIVATE_PATH alias"
        try:
            alias.symlink_to(self.path)
        except (OSError, NotImplementedError):
            return
        self.invalid(self.call(path=alias))

    @unittest.skipUnless(hasattr(os, "mkfifo"), "FIFO unavailable")
    def test_fifo_refused(self):
        fifo = self.root/"PRIVATE_PATH fifo"
        os.mkfifo(fifo)
        self.invalid(self.call(path=fifo))

    def instrument(self, code, extra=()):
        return subprocess.run([sys.executable, "-B", "-c", code, str(SCRIPT), str(self.path),
                               str(self.root), *self.args(extra=extra)],
                              cwd=ROOT, capture_output=True, timeout=30)

    def test_actual_read_is_single_explicit_bounded_stream_no_other_operations(self):
        content = random.Random(72).randbytes(2*MIB+13)
        self.path.write_bytes(content)
        (self.root/"UNSELECTED_PRIVATE").write_bytes(b"not selected")
        before = self.snap()
        code = r"""
import json, os, runpy, sys
script, inp, root = sys.argv[1:4]
args = sys.argv[4:]
key=lambda path: os.path.normcase(os.path.abspath(os.fsdecode(path)))
selected, scope = key(inp), key(root)
opens, reads, closes = [], [], []
orig_fdopen=os.fdopen
class Tracked:
    def __init__(self, stream): self.stream=stream
    def __enter__(self): return self
    def __exit__(self,*a): self.stream.close(); closes.append("closed")
    def fileno(self): return self.stream.fileno()
    def read(self,n):
        assert 1 <= n <= 1024*1024
        b=self.stream.read(n); reads.append([n,len(b)]); return b
def fdopen(fd,*a,**kw):
    assert a==("rb",) and kw=={"buffering":0}
    return Tracked(orig_fdopen(fd,*a,**kw))
os.fdopen=fdopen
def observe(event, args):
    if event in ("socket.__new__", "socket.connect", "socket.getaddrinfo", "subprocess.Popen",
                 "os.mkdir", "os.remove", "os.rename", "os.rmdir"):
        raise RuntimeError("unexpected operation")
    if event in ("os.listdir", "os.scandir") and isinstance(args[0], (str,bytes)):
        path = key(args[0])
        if path == scope or path.startswith(scope+os.sep):
            raise RuntimeError("unexpected discovery")
    if event=="open" and isinstance(args[0],(str,bytes)):
        path=key(args[0])
        if path == scope or path.startswith(scope+os.sep):
            if path != selected or args[2] & (os.O_WRONLY|os.O_RDWR|os.O_CREAT):
                raise RuntimeError("unexpected file access")
            opens.append(path)
sys.addaudithook(observe)
sys.argv=[script,*args]
try:runpy.run_path(script,run_name="__main__")
except SystemExit:
    print(json.dumps({"opens":opens,"reads":reads,"closes":closes}),file=sys.stderr)
    raise
"""
        p = self.instrument(code, extra=("--max-bytes", str(len(content))))
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(p.stdout, self.call(extra=("--max-bytes", str(len(content)))).stdout)
        audit = json.loads(p.stderr)
        self.assertEqual(audit, {"opens":[os.path.normcase(os.path.abspath(self.path))],
                         "reads":[[MIB,MIB],[MIB,MIB],[14,13],[1,0]],"closes":["closed"]})
        self.assertEqual(self.snap(), before)

    def test_actual_metadata_change_before_open_refuses(self):
        # Instrument a real file replacement between lstat and open; deterministic,
        # not a claim of race-proof cross-platform sandbox behavior.
        replacement = self.root/"replacement"
        replacement.write_bytes(self.path.read_bytes())
        os.utime(replacement, ns=(1_700_000_000_000_000_000,1_700_000_000_000_000_000))
        code = r"""
import os, runpy, sys
script, inp, root = sys.argv[1:4]
args=sys.argv[4:]
orig=os.open
swapped=False
def replace(path, flags, *a, **kw):
    global swapped
    if isinstance(path,(str,bytes,os.PathLike)) and os.path.abspath(path)==os.path.abspath(inp) and not swapped:
        os.replace(os.path.join(root,"replacement"),inp);swapped=True
    return orig(path,flags,*a,**kw)
os.open=replace
sys.argv=[script,*args]
runpy.run_path(script,run_name="__main__")
"""
        p = self.instrument(code)
        self.invalid(p)
        self.assertIn(b"changed before reading", p.stderr)
        self.assertFalse(replacement.exists())

    @unittest.skipUnless(os.name=="posix", "real concurrent file edits tested on POSIX")
    def test_actual_metadata_change_during_read_and_cap_plus_one(self):
        # Inject a real file edit after the first read of one FileIO stream.
        # Changing data and its metadata must produce no report.
        code = r"""
import os, runpy, sys
script, inp, root=sys.argv[1:4]
mode=os.environ["MUTATION_MODE"]
args=sys.argv[4:]
orig=os.fdopen
class Changing:
    def __init__(self,stream):self.stream=stream;self.done=False
    def __enter__(self):return self
    def __exit__(self,*a):self.stream.close()
    def fileno(self):return self.stream.fileno()
    def read(self,n):
        b=self.stream.read(n)
        if b and not self.done:
            self.done=True
            if mode=="growth":
                with open(inp,"ab") as f:f.write(b"more")
            else:
                with open(inp,"r+b") as f:f.write(b"X")
                os.utime(inp,ns=(1700000000000000000,1700000000000000000))
        return b
def fdopen(fd,*a,**kw):return Changing(orig(fd,*a,**kw))
os.fdopen=fdopen
sys.argv=[script,*args]
runpy.run_path(script,run_name="__main__")
"""
        for mode,expected in (("growth",b"exceeded the configured byte cap"),("same-size",b"changed while reading")):
            self.path.write_bytes(EXAMPLE.read_bytes())
            p=subprocess.run([sys.executable,"-B","-c",code,str(SCRIPT),str(self.path),str(self.root),
                              *self.args(extra=("--max-bytes","109"))],cwd=ROOT,capture_output=True,
                             env={**os.environ,"MUTATION_MODE":mode},timeout=30)
            self.invalid(p)
            self.assertIn(expected,p.stderr)

    def test_closed_stdout_no_traceback(self):
        r,w=os.pipe()
        os.close(r)
        with os.fdopen(w,"wb",buffering=0) as sink:
            p=subprocess.run([sys.executable,"-B",str(SCRIPT),*self.args()],
                             cwd=ROOT,stdout=sink,stderr=subprocess.PIPE,timeout=30)
        self.assertEqual(p.returncode,2)
        self.assertIn(b"unable to write report",p.stderr)
        self.assertNotIn(b"Traceback",p.stderr)
        self.assertNotIn(b"Exception ignored",p.stderr)


if __name__=="__main__":
    unittest.main()
