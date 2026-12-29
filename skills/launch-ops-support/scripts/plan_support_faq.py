#!/usr/bin/env python3
"""Plan a local Korean FAQ intake backlog from anonymous category counts."""
import argparse
from datetime import date
import json
import os
from pathlib import Path
import re
import stat
import sys

MAX_BYTES = 64 * 1024
MAX_COUNT = 1_000_000_000
SLUG = re.compile(r"[a-z][a-z0-9]*(?:-[a-z0-9]+)*", re.ASCII)
VERSION = re.compile(r"(?:0|[1-9][0-9]{0,8})\.(?:0|[1-9][0-9]{0,8})\.(?:0|[1-9][0-9]{0,8})", re.ASCII)
DATE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", re.ASCII)
FAQ_STATES = ("unknown", "missing", "draft", "published")
FAQ_REASONS = {"unknown": "faq_status_unknown", "missing": "faq_draft_needed",
               "draft": "faq_draft_review_needed"}
MANUAL_CATEGORIES = {"purchase-billing", "account-access", "privacy-request", "data-loss"}

# Internal FAQ/intake outlines, not a customer reply or a known cause.
TEMPLATES = {
    "startup-crash": (
        "앱이 시작되지 않거나 화면이 갑자기 종료되나요?",
        ("관련 앱 버전과 OS 종류/버전(필요한 범위만)", "종료·로딩이 생긴 화면 또는 단계, 반복 여부"),
        ("실제 같은 버전에서 재현한 결과와 확인된 우회 절차만 정리", "원인이나 복구 시점은 확인 전 단정하지 않기"),
    ),
    "performance": (
        "어느 화면이나 동작에서 사용이 느리게 느껴지나요?",
        ("영향을 받는 화면·동작, 반복 여부", "필요한 경우 OS 종류/버전과 네트워크 연결 여부"),
        ("실제 같은 조건에서 관측한 성능 근거 확인", "미검증 성능 개선이나 모든 기기에서의 결과를 약속하지 않기"),
    ),
    "sync": (
        "기록의 동기화 또는 오프라인 상태가 예상과 다른가요?",
        ("문제가 발생한 기능과 동작 순서", "온라인/오프라인 상태와 동기화 표시 여부"),
        ("해당 버전의 실제 동기화·저장 정책과 재현 결과 확인", "원본 데이터 삭제·재설치나 강제 동기화를 권하지 않기"),
    ),
    "data-loss": (
        "기록이나 저장 데이터가 보이지 않나요?",
        ("영향 범위가 나타난 기능과 마지막 확인된 동작 순서", "실제 데이터 내용이나 파일은 받지 않고 표시 상태만 확인"),
        ("데이터 변경을 추가로 일으키지 않는 확인 절차와 실제 백업·복구 가능성 확인",
         "삭제·재설치·계정 변경·복구는 영향과 별도 승인 없이는 수행 또는 권고하지 않기"),
    ),
    "game-progress": (
        "게임 진행 또는 보상 표시가 예상과 다른가요?",
        ("게임 모드·단계와 문제 발생 시 조작 순서", "진행 표시 상태와 반복 여부, 계정 식별자 제외"),
        ("해당 버전의 실제 저장·게임 규칙 및 재현 여부 확인", "복구·진행 보장·보상 지급 또는 재설정 약속 금지"),
    ),
    "purchase-billing": (
        "구매 후 표시, 결제 또는 복원 안내가 필요하신가요?",
        ("구매 플랫폼과 문의 구분(결제 표시/구매 항목 표시/공식 절차 문의)", "이 도구나 공개 채널에는 구매 기록 원문·거래 ID·결제수단 정보를 받지 않기"),
        ("실제 구매 채널의 현재 공식 정책과 권한 있는 지원 경로를 사람에게 확인받기",
         "환불 승인·청구 취소·구매 복원·보상이나 지급을 약속하지 않기"),
    ),
    "account-access": (
        "계정 접속 과정 중 어느 단계에서 문제가 있나요?",
        ("접속 단계와 일반적인 오류 유형(식별 정보 없이)", "해당 앱 버전과 대상 플랫폼"),
        ("권한 있는 공식 계정 지원 경로와 승인 범위 확인", "암호·OTP·인증정보 수집, 계정 우회 또는 복구 실행 금지"),
    ),
    "privacy-request": (
        "개인정보 관련 공식 문의 경로 안내가 필요하신가요?",
        ("원하는 안내의 종류(삭제/열람/처리 문의 등)만 비식별로 구분", "이 도구나 공개 채널에 본인 정보·요청 대상 원문을 받지 않기"),
        ("현재 실제 서비스의 공식 개인정보 요청 절차와 담당자의 권한 확인",
         "실제 본인 확인·삭제·열람·전송 또는 처리 기한 약속은 하지 않기"),
    ),
    "accessibility": (
        "어느 화면이나 상호작용에 접근하기 어렵나요?",
        ("영향 화면·입력 동작과 사용 중인 접근 기능 종류(필요한 경우만)", "개인 건강 상태나 장애 세부 정보는 수집하지 않기"),
        ("실제 해당 버전에서 키보드/터치/보조 기능 등 필요한 경로를 검수", "확인하지 않은 접근성 충족이나 개선 일정을 단정하지 않기"),
    ),
    "feature-howto": (
        "사용하려는 기능을 찾거나 진행하는 데 도움이 필요하신가요?",
        ("사용 중인 앱 버전과 찾으려는 기능 또는 화면", "현재 보이는 화면 단계, 개인 콘텐츠 제외"),
        ("현재 제공된 실제 기능 및 버전의 사용 절차만 확인", "계획 기능을 출시 기능으로 설명하거나 미확인 요금·조건을 약속하지 않기"),
    ),
    "bug-other": (
        "다른 동작 오류가 어느 단계에서 발생하나요?",
        ("영향 화면 또는 기능과 반복 가능한 동작 순서", "OS 종류/버전은 재현에 필요한 경우만"),
        ("실제 재현 결과와 안전하게 확인 가능한 절차 검토", "사용자 데이터를 변경하는 해결책이나 수정 기한을 임의 제시하지 않기"),
    ),
    "other": (
        "어떤 이용 과정에 안내가 필요한가요?",
        ("관련 기능·화면과 요청 유형만 구분", "민감정보·실제 고객 텍스트를 받지 않기"),
        ("확인된 서비스 범위와 권한 있는 지원 경로를 직접 확인", "정확한 원인·정책·과정·해결 여부를 추정하지 않기"),
    ),
}
CATEGORIES = tuple(sorted(TEMPLATES))
COMMON_AVOID = (
    "비밀번호·OTP·API 키·세션 토큰·계정 식별자를 요구하지 않기",
    "카드번호·계좌번호·거래 ID·개인 식별정보·개인 원본 로그/스크린샷을 요구하지 않기",
    "실제 고객 메시지, 환불·복구·삭제·보상·계정 조치나 확정 기한 약속을 생성/발송/실행하지 않기",
)


class InputError(ValueError):
    """Invalid or unreadable input; no report is emitted."""


class SafeParser(argparse.ArgumentParser):
    def error(self, _message):
        self.print_usage(sys.stderr)
        self.exit(2, "error: invalid arguments; see --help\n")


def reject_duplicates(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise InputError("duplicate JSON key")
        result[key] = value
    return result


def bounded_integer(token):
    if len(token) > 10 or token.startswith("-"):
        raise InputError("unsupported integer")
    return int(token)


def reject_number(_value):
    raise InputError("unsupported numeric value")


def regular(st):
    reparse = getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400)
    return stat.S_ISREG(st.st_mode) and not (getattr(st, "st_file_attributes", 0) & reparse)


def read_input(path):
    # Explicit regular leaf, trusted stationary parent; not a sandbox.
    fd = None
    try:
        original = path.lstat()
        if not regular(original):
            raise InputError("input must be a regular file, not a link or reparse point")
        if original.st_size > MAX_BYTES:
            raise InputError("input exceeds 64 KiB")
        flags = (os.O_RDONLY | getattr(os, "O_BINARY", 0)
                 | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0))
        fd = os.open(path, flags)
        with os.fdopen(fd, "rb") as stream:
            fd = None
            opened = os.fstat(stream.fileno())
            if (not regular(opened) or (opened.st_dev, opened.st_ino)
                    != (original.st_dev, original.st_ino)):
                raise InputError("input changed or is not a regular file")
            if opened.st_size > MAX_BYTES:
                raise InputError("input exceeds 64 KiB")
            raw = stream.read(MAX_BYTES + 1)
    except InputError:
        raise
    except (OSError, ValueError):
        raise InputError("cannot read input") from None
    finally:
        if fd is not None:
            try:
                os.close(fd)
            except OSError:
                pass
    if len(raw) > MAX_BYTES:
        raise InputError("input exceeds 64 KiB")
    try:
        return json.loads(raw.decode("utf-8", "strict"), object_pairs_hook=reject_duplicates,
                          parse_int=bounded_integer, parse_float=reject_number,
                          parse_constant=reject_number)
    except (UnicodeError, json.JSONDecodeError, RecursionError):
        raise InputError("input must be valid UTF-8 JSON without a BOM") from None


def exact(value, fields, label):
    if type(value) is not dict or set(value) != set(fields):
        raise InputError(f"{label}: expected exactly {', '.join(sorted(fields))}")


def day(value, label):
    if type(value) is not str or not DATE.fullmatch(value):
        raise InputError(f"{label}: expected actual YYYY-MM-DD date")
    try:
        result = date.fromisoformat(value)
    except ValueError:
        raise InputError(f"{label}: expected actual YYYY-MM-DD date") from None
    if result.year < 1900:
        raise InputError(f"{label}: expected year 1900 through 9999")
    return result


def count(value, label):
    if type(value) is not int or not 0 <= value <= MAX_COUNT:
        raise InputError(f"{label}: expected integer 0 through {MAX_COUNT}")
    return value


def validate(value):
    exact(value, ("schema_version", "release", "window", "rows"), "input")
    if type(value["schema_version"]) is not int or value["schema_version"] != 1:
        raise InputError("schema_version: expected integer 1")
    release = value["release"]
    exact(release, ("app", "target", "version"), "release")
    app = release["app"]
    if type(app) is not str or not 1 <= len(app) <= 63 or not SLUG.fullmatch(app):
        raise InputError("release.app: expected local lowercase ASCII slug")
    target = release["target"]
    if type(target) is not str or target not in ("android", "ios"):
        raise InputError("release.target: expected android or ios")
    version = release["version"]
    if type(version) is not str or not VERSION.fullmatch(version):
        raise InputError("release.version: expected X.Y.Z with 1 through 9 digits per component")
    window = value["window"]
    exact(window, ("timezone", "start_date", "end_date"), "window")
    if type(window["timezone"]) is not str or window["timezone"] != "Asia/Seoul":
        raise InputError("window.timezone: expected Asia/Seoul")
    start = day(window["start_date"], "window.start_date")
    end = day(window["end_date"], "window.end_date")
    if not 1 <= (end - start).days + 1 <= 31:
        raise InputError("window: expected 1 through 31 inclusive dates")
    rows = value["rows"]
    if type(rows) is not list or len(rows) > len(CATEGORIES):
        raise InputError("rows: expected 0 through 12 explicit category objects")
    observed = {}
    for row in rows:
        exact(row, ("category", "inquiry_count", "unresolved_count", "faq_state"), "row")
        category = row["category"]
        if type(category) is not str or category not in TEMPLATES:
            raise InputError("row.category: expected a supported category")
        if category in observed:
            raise InputError("rows: duplicate category")
        inquiries = count(row["inquiry_count"], "row.inquiry_count")
        unresolved = count(row["unresolved_count"], "row.unresolved_count")
        if unresolved > inquiries:
            raise InputError("row: unresolved_count exceeds inquiry_count")
        state = row["faq_state"]
        if type(state) is not str or state not in FAQ_STATES:
            raise InputError("row.faq_state: expected unknown, missing, draft or published")
        observed[category] = (inquiries, unresolved, state)
    return {"app": app, "target": target, "version": version}, {
        "timezone": "Asia/Seoul", "start_date": start.isoformat(), "end_date": end.isoformat(),
    }, observed


def outline(category):
    question, intake, verification = TEMPLATES[category]
    return {
        "question_ko": question,
        "minimum_non_sensitive_context_ko": list(intake),
        "verify_before_answer_ko": list(verification),
        "do_not_collect_or_execute_ko": list(COMMON_AVOID),
    }


def build_report(value):
    release, window, observed = validate(value)
    rows = []
    for category in sorted(observed):
        inquiries, unresolved, state = observed[category]
        reasons = []
        if inquiries and state in FAQ_REASONS:
            reasons.append(FAQ_REASONS[state])
        if unresolved:
            reasons.append("unresolved_intake_review")
        rows.append({"category": category, "inquiry_count": inquiries,
                     "unresolved_count": unresolved, "faq_state": state,
                     "manual_sensitive_route": category in MANUAL_CATEGORIES,
                     "review_reasons": reasons})
    queue = [{**row, "internal_intake_outline": outline(row["category"])}
             for row in sorted(rows, key=lambda x: (-x["unresolved_count"], -x["inquiry_count"], x["category"]))
             if row["review_reasons"]]
    supplied_inquiries = sum(row["inquiry_count"] for row in rows)
    supplied_unresolved = sum(row["unresolved_count"] for row in rows)
    unreported = [category for category in CATEGORIES if category not in observed]
    status = ("no_records" if not rows else
              "no_observed_inquiries" if not supplied_inquiries else
              "review_required" if queue else "no_declared_review_items")
    return {
        "schema_version": 1, "scope": "local_declared_support_faq_planning",
        "status": status, "data_verified": False, "publication_approved": False,
        "external_actions_performed": False,
        "release": release, "window": window,
        "summary": {
            "supported_categories": len(CATEGORIES), "provided_categories": len(rows),
            "unreported_categories": len(unreported),
            "categories_with_observed_inquiries": sum(row["inquiry_count"] > 0 for row in rows),
            "provided_inquiries": supplied_inquiries, "provided_unresolved": supplied_unresolved,
            "review_queue_items": len(queue),
        },
        "provided_categories": rows, "unreported_categories": unreported,
        "review_queue": queue,
    }


def render_text(report):
    release, window, summary = report["release"], report["window"], report["summary"]
    lines = [
        f"한국어 지원 FAQ 검토 계획: {report['status']}",
        f"{release['app']} / {release['target']} / v{release['version']}"
        f" | Asia/Seoul {window['start_date']} ~ {window['end_date']}",
        f"제공 범주 {summary['provided_categories']}/{summary['supported_categories']}"
        f" (미제공 {summary['unreported_categories']}) | 제공 문의 {summary['provided_inquiries']}"
        f" | 미해결 {summary['provided_unresolved']} | 검토 항목 {summary['review_queue_items']}",
        "제공한 비식별 집계만 사용. 미제공 범주는 관측 0이 아니며 실제 문의·FAQ 상태·자료 완전성 검증 없음.",
        "미해결건→문의건→범주 ID 순으로 내부 검토; 심각도·긴급성·SLA·실제 해결 여부 판단 아님.",
        "고객 답변 생성/발송, 환불·복구·삭제·보상·계정 조치와 정책/게시 승인 없음.",
        "", "제공 관측 범주:",
    ]
    for row in report["provided_categories"]:
        cue = " | 민감 운영 범주: 별도 사람 확인" if row["manual_sensitive_route"] else ""
        lines.append(f"- {row['category']}: 문의 {row['inquiry_count']} / 미해결 {row['unresolved_count']}"
                     f" | FAQ 선언 {row['faq_state']}{cue}")
    if report["unreported_categories"]:
        lines += ["", "미제공 범주 (측정값 없음): " + ", ".join(report["unreported_categories"])]
    lines += ["", "내부 검토 큐 / FAQ 조사 초안 (고객 응답문 아님):"]
    for row in report["review_queue"]:
        data = row["internal_intake_outline"]
        lines += ["", f"- {row['category']}: 문의 {row['inquiry_count']} / 미해결 {row['unresolved_count']}"
                  f" | FAQ 선언 {row['faq_state']} | 이유 {', '.join(row['review_reasons'])}",
                  "  내부 FAQ 질문: " + data["question_ko"]]
        if row["manual_sensitive_route"]:
            lines.append("  민감 운영 범주: 권한 있는 사람이 공식 경로·영향·별도 승인을 확인.")
        lines.extend("  최소 확인: " + text for text in data["minimum_non_sensitive_context_ko"])
        lines.extend("  답변 전 검토: " + text for text in data["verify_before_answer_ko"])
        lines.extend("  금지: " + text for text in data["do_not_collect_or_execute_ko"])
    if not report["review_queue"]:
        lines.append("제공한 자료의 내부 검토 조건에 해당하는 항목 없음; 실제 지원 상태 확인은 별도.")
    return "\n".join(lines)


def discard_failed_stdout():
    try:
        fd = sys.stdout.fileno()
        null_fd = os.open(os.devnull, os.O_WRONLY)
        if null_fd != fd:
            try:
                os.dup2(null_fd, fd)
            finally:
                os.close(null_fd)
    except (OSError, ValueError, AttributeError):
        pass


def main():
    parser = SafeParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--input", action="append", required=True, help="explicit local UTF-8 JSON file")
    parser.add_argument("--output", action="append", choices=("text", "json"), help="stdout format (default: text)")
    args = parser.parse_args()
    try:
        if len(args.input) != 1 or not args.input[0]:
            raise InputError("provide --input exactly once with a nonempty pathname")
        if args.output is not None and len(args.output) != 1:
            raise InputError("provide --output at most once")
        report = build_report(read_input(Path(args.input[0])))
        fmt = args.output[0] if args.output else "text"
        payload = json.dumps(report, ensure_ascii=False, indent=2) if fmt == "json" else render_text(report)
    except InputError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    try:
        sys.stdout.buffer.write((payload + "\n").encode("utf-8"))
        sys.stdout.buffer.flush()
    except (OSError, ValueError):
        discard_failed_stdout()
        print("error: unable to write report", file=sys.stderr)
        return 2
    return 0 if report["status"] == "no_declared_review_items" else 1


if __name__ == "__main__":
    raise SystemExit(main())
