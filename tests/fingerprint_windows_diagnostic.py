"""Fail-only CI diagnosis for the existing synthetic fingerprint tests.

This standalone probe never changes production, assertions or test exit status.
It prints only fixed labels, field equalities, timestamp deltas and result codes.
It does not print host paths, file IDs, volume IDs, file contents or environment.
"""
import hashlib
import json
import os
from pathlib import Path
import platform
import stat
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "skills/launch-ops-support/scripts/fingerprint_artifact.py"
EXAMPLE = ROOT / "skills/launch-ops-support/assets/artifact-synthetic.txt"
FIELDS = ("st_dev", "st_ino", "st_size", "st_mtime_ns", "st_ctime_ns", "st_birthtime_ns")
META = ["--app","orbit-garden","--target","ios","--version","0.1.0",
        "--build-id","12.1","--source-commit","0123456789abcdef0123456789abcdef01234567",
        "--recorded-at","2027-01-04T00:30:00Z","--output","json"]
CHILD = r"""
import json, os, runpy, stat, sys
from pathlib import Path
script, selected = sys.argv[1:3]
args=sys.argv[3:]
fields=("st_dev","st_ino","st_size","st_mtime_ns","st_ctime_ns","st_birthtime_ns")
key=lambda p:os.path.normcase(os.path.abspath(os.fsdecode(p)))
selected=key(selected)
path_stats=[]; fd_stats=[]; chosen_fd=None
original_lstat, original_open, original_fstat = Path.lstat, os.open, os.fstat
def serial(s):
    return {**{k:getattr(s,k,None) for k in fields},
            "regular":stat.S_ISREG(s.st_mode),
            "reparse":bool(getattr(s,"st_file_attributes",0)&getattr(stat,"FILE_ATTRIBUTE_REPARSE_POINT",0x400))}
def lstat(path,*a,**kw):
    result=original_lstat(path,*a,**kw)
    if isinstance(path,(str,bytes,os.PathLike)) and key(path)==selected:
        path_stats.append(serial(result))
    return result
def op(path,flags,*a,**kw):
    global chosen_fd
    fd=original_open(path,flags,*a,**kw)
    if isinstance(path,(str,bytes,os.PathLike)) and key(path)==selected:
        chosen_fd=fd
    return fd
def fstat(fd):
    result=original_fstat(fd)
    if fd==chosen_fd:
        fd_stats.append(serial(result))
    return result
def pair(a,b):
    eq={k:(None if a[k] is None or b[k] is None else a[k]==b[k]) for k in fields}
    deltas={k:(None if a[k] is None or b[k] is None else b[k]-a[k])
            for k in ("st_size","st_mtime_ns","st_ctime_ns","st_birthtime_ns")}
    return {"equal":eq,"delta":deltas}
def own(s):
    return {"regular":s["regular"],"reparse":s["reparse"],
            "ctime_equals_birthtime":None if s["st_birthtime_ns"] is None else s["st_ctime_ns"]==s["st_birthtime_ns"]}
Path.lstat=lstat;os.open=op;os.fstat=fstat
sys.argv=[script,*args]
try:
    runpy.run_path(script,run_name="__main__")
except SystemExit:
    payload={"path_snapshots":len(path_stats),"fd_snapshots":len(fd_stats)}
    if path_stats and fd_stats:
        a,b=path_stats[0],fd_stats[0]
        payload["initial_path_vs_fd"]=pair(a,b)
        payload["initial_path"]=own(a);payload["initial_fd"]=own(b)
    if len(path_stats)>=2:payload["path_before_after"]=pair(path_stats[0],path_stats[-1])
    if len(fd_stats)>=2:payload["fd_before_after"]=pair(fd_stats[0],fd_stats[-1])
    if len(path_stats)>=2 and len(fd_stats)>=2:payload["final_path_vs_fd"]=pair(path_stats[-1],fd_stats[-1])
    print("FINGERPRINT_DIAG "+json.dumps(payload,sort_keys=True),file=sys.stderr)
    raise
"""


def frame(value):
    return {k: getattr(value,k,None) for k in FIELDS}


def compare(a,b):
    a,b=frame(a),frame(b)
    return {
        "equal":{k:None if a[k] is None or b[k] is None else a[k]==b[k] for k in FIELDS},
        "delta":{k:None if a[k] is None or b[k] is None else b[k]-a[k]
                 for k in ("st_size","st_mtime_ns","st_ctime_ns","st_birthtime_ns")},
    }


def direct_probe(path, expected):
    flags=(os.O_RDONLY|getattr(os,"O_BINARY",0)|getattr(os,"O_NOFOLLOW",0)|getattr(os,"O_NONBLOCK",0))
    initial=path.lstat()
    fd=os.open(path,flags)
    try:
        opened=os.fstat(fd)
        actual=os.read(fd,4096)
        eof=os.read(fd,1)
        after=os.fstat(fd)
        final=path.lstat()
    finally:
        os.close(fd)
    assert actual==expected and not eof
    assert all(stat.S_ISREG(s.st_mode) for s in (initial,opened,after,final))
    return {"initial_path_vs_fd":compare(initial,opened),
            "path_before_after":compare(initial,final),
            "fd_before_after":compare(opened,after),
            "final_path_vs_fd":compare(final,after)}


def actual_cli(path, expected):
    p=subprocess.run([sys.executable,"-B","-c",CHILD,str(SCRIPT),str(path),
                      "--artifact",str(path),*META],cwd=ROOT,capture_output=True,timeout=15)
    # Avoid emitting arbitrary stderr, traceback paths, or report content.
    lines=p.stderr.decode("utf-8",errors="replace").splitlines()
    traces=[s[len("FINGERPRINT_DIAG "):] for s in lines if s.startswith("FINGERPRINT_DIAG ")]
    assert len(traces)==1
    reason=("changed_before_reading" if any("artifact metadata changed before reading" in s for s in lines)
            else "changed_while_reading" if any("artifact changed while reading" in s for s in lines)
            else "no_error" if p.returncode==0 else "other_error")
    valid=False
    if p.returncode==0:
        result=json.loads(p.stdout)
        valid=(result["observed"]=={"bytes":len(expected),"sha256":hashlib.sha256(expected).hexdigest()}
               and result["release_approved"] is False)
        assert valid
    else:
        assert not p.stdout
    paired=json.loads(traces[0])
    assert paired["path_snapshots"] in (1,2) and paired["fd_snapshots"] in (1,2)
    assert "initial_path_vs_fd" in paired
    if p.returncode==0:
        assert paired["path_snapshots"]==paired["fd_snapshots"]==2
    return {"return_code":p.returncode,"reason":reason,"valid_success_report":valid,
            "stdout_bytes":len(p.stdout),"paired_original_cli_frames":paired}


def main():
    expected=EXAMPLE.read_bytes()
    assert len(expected)==109 and hashlib.sha256(expected).hexdigest()=="513472840d1385d16b424c1ea11dd1058a721e1aedfc2b217199722008f0cec3"
    with tempfile.TemporaryDirectory(prefix="fingerprint diagnostic ") as t:
        folder=Path(t)
        fresh=folder/"fresh.txt"; fresh.write_bytes(expected)
        edited=folder/"edited.txt"; edited.write_bytes(b"X"+expected[1:])
        time.sleep(0.1)
        # Deterministic benign metadata update before either observation.
        edited.write_bytes(expected)
        os.utime(edited,ns=(1_700_000_000_000_000_000,1_700_000_000_000_000_000))
        cases=[]
        for label,path in (("checked_in_synthetic",EXAMPLE),("fresh_temporary",fresh),("edited_temporary",edited)):
            before=path.stat()
            actual=actual_cli(path,expected)
            direct=direct_probe(path,expected)
            after=path.stat()
            assert path.read_bytes()==expected
            assert compare(before,after)["equal"]["st_size"] is True
            assert compare(before,after)["equal"]["st_mtime_ns"] is True
            cases.append({"fixture":label,"actual_old_cli":actual,"direct_control":direct})
    print(json.dumps({"schema_version":1,"purpose":"fail_only_synthetic_fingerprint_metadata_probe",
                      "runtime":list(sys.version_info[:3]),"platform":platform.system(),
                      "machine":platform.machine(),"cases":cases},sort_keys=True))
    return 0


if __name__=="__main__":
    try:
        exit_code=main()
    except (Exception, KeyboardInterrupt):
        # An unexpected error can contain a checkout path or synthetic temp
        # pathname (including subprocess argv). Never emit its raw traceback.
        try:
            sys.stderr.write("error: synthetic fingerprint diagnostic failed\n")
            sys.stderr.flush()
        except (OSError, ValueError):
            pass
        exit_code=2
    raise SystemExit(exit_code)
