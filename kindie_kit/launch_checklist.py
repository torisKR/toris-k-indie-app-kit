"""Read-only operational handoff for one explicitly identified app release.

The input records declarations, not evidence content or release authorization.
"""

import json
import os
import sys

# Reuse the active pipeline module passed by the entrypoint. Importing
# kindie_kit.__main__ while running with -m would load a second module instance.


# Stable ordered local workflow suggestions; these are NOT store requirements.
TASKS = (
    ("privacy_review",
     "Review actual data use, third-party components and the applicable privacy disclosures.",
     "Stop if actual behavior and disclosures disagree or remain unknown."),
    ("release_notes",
     "Record the intended changes and user-visible known limitations for this version.",
     "Stop if the intended release scope or known limitations are unclear."),
    ("support_contact",
     "Review the actual support route, response ownership and safe information requests.",
     "Stop if no responsible support route is confirmed."),
    ("monitoring_plan",
     "Record what to observe, where to observe it and when to review early results.",
     "Stop if release health cannot be observed or no review owner is known."),
    ("incident_triage",
     "Record incident severity, evidence collection, responsibility and escalation.",
     "Stop if an incident cannot be assessed without exposing private information."),
    ("rollback_plan",
     "Review feasible platform-specific recovery and its data, user and approval implications.",
     "Stop if recovery is unknown; any actual rollback needs separate authorization."),
    ("release_candidate_review",
     "Record review feedback for the exact version, target and intended scope.",
     "Stop if review is unresolved; actual submission requires separate human approval."),
)
TASK_IDS = {task[0] for task in TASKS}
STATES = {"pending", "recorded", "blocked"}


def parse_checklist(value, pipeline):
    document = pipeline.exact_fields(value, {"schema_version", "app", "version", "target", "tasks"},
                            "launch checklist")
    if type(document["schema_version"]) is not int or document["schema_version"] != 1:
        raise pipeline.InvalidInput("launch checklist.schema_version must be integer 1")
    slug = pipeline.bounded_text(document["app"], "launch checklist.app", 63)
    if not pipeline.SLUG.fullmatch(slug):
        raise pipeline.InvalidInput("launch checklist.app must use a lowercase ASCII app slug")
    version = document["version"]
    if type(version) is not str or not pipeline.VERSION.fullmatch(version):
        raise pipeline.InvalidInput("launch checklist.version must be canonical major.minor.patch")
    pipeline.enum(document["target"], pipeline.TARGETS, "launch checklist.target")
    records = pipeline.exact_fields(document["tasks"], TASK_IDS, "launch checklist.tasks")
    for task_id, _, _ in TASKS:
        where = "launch checklist.tasks." + task_id
        record = pipeline.exact_fields(records[task_id], {"state", "evidence"}, where)
        pipeline.enum(record["state"], STATES, where + ".state")
        pipeline.optional_path(record["evidence"], where + ".evidence")
    return document


def select_release(apps, checklist, pipeline):
    app = next((a for a in apps if a["slug"] == checklist["app"]), None)
    if app is None:
        raise pipeline.InvalidInput("launch checklist app is not declared in the app manifest")
    if app["version"] != checklist["version"]:
        raise pipeline.InvalidInput("launch checklist version does not match the declared app version")
    target = checklist["target"]
    if target not in app["targets"]:
        raise pipeline.InvalidInput("launch checklist target is not declared for the app")
    # Validate the full app manifest first, then run the original path check
    # only for the requested app, its assets, and its selected target.
    return {**app, "targets": [target], "verification": {target: app["verification"][target]}}


def report_checklist(root, checklist, app, pipeline):
    local = pipeline.make_report("check", root, [app])
    root_exists = not any(f["code"] == "source_root_missing" for f in local["findings"])
    app_root = root.joinpath(*app["source_root"].split("/"))
    records = []
    findings = []
    paths_checked = 0

    for task_id, action, stop_if in TASKS:
        record = checklist["tasks"][task_id]
        state = record["state"]
        evidence = record["evidence"]
        if evidence is None:
            evidence_state = "not_declared"
        elif not root_exists:
            evidence_state = "not_checked_source_root_missing"
        else:
            paths_checked += 1
            _, evidence_stat = pipeline.inspect_relative(app_root, evidence, "file")
            evidence_state = "present" if evidence_stat is not None else "missing"
        if state != "recorded":
            findings.append({"task": task_id, "code": "task_not_recorded"})
        if evidence_state == "missing" or (state == "recorded" and evidence_state == "not_declared"):
            findings.append({"task": task_id, "code": "task_evidence_missing"})
        # A missing app source root is already a local finding. Do not claim
        # that any path beneath that absent root was inspected or is missing.
        records.append({
            "task": task_id,
            "declared_state": state,
            "evidence_path_state": evidence_state,
            "action": action,
            "stop_if": stop_if,
        })

    findings.sort(key=lambda f: (f["task"], f["code"]))
    summary = {
        "tasks": len(records),
        "recorded_path_present": sum(r["declared_state"] == "recorded" and
                                     r["evidence_path_state"] == "present" for r in records),
        "recorded_without_present_path": sum(r["declared_state"] == "recorded" and
                                             r["evidence_path_state"] != "present" for r in records),
        "declared_pending": sum(r["declared_state"] == "pending" for r in records),
        "declared_blocked": sum(r["declared_state"] == "blocked" for r in records),
        "operational_path_checks": paths_checked,
        "local_findings": len(local["findings"]),
        "operational_findings": len(findings),
    }
    return {
        "schema_version": 1,
        "command": "launch-checklist",
        "status": "findings" if local["findings"] or findings else "clean",
        "scope": "selected_release_declarations_and_explicit_path_metadata_only",
        "release_approved": False,
        "release": {"app": app["slug"], "kind": app["kind"], "version": app["version"],
                    "target": checklist["target"]},
        "summary": summary,
        "local_check": local,
        "operational_tasks": records,
        "operational_findings": findings,
        "manual_gates": [
            {"gate": gate, "state": "manual_required", "description": description}
            for gate, description in pipeline.MANUAL_GATES
        ],
    }


def as_text(report):
    release = report["release"]
    summary = report["summary"]
    lines = [
        f"K-Indie App Kit launch-checklist: {report['status']}",
        f"Release: {release['app']} / {release['target']} ({release['kind']}, v{release['version']})",
        f"Local findings: {summary['local_findings']} | Operational findings: {summary['operational_findings']}",
        f"Operational declarations: {summary['recorded_path_present']}/{summary['tasks']} recorded with path present"
        f" | Pending: {summary['declared_pending']} | Blocked: {summary['declared_blocked']}"
        f" | Recorded without present path: {summary['recorded_without_present_path']}"
        f" | Operational path checks: {summary['operational_path_checks']}",
        "",
        "Selected app and target local check:",
    ]
    for finding in report["local_check"]["findings"]:
        target = f" / {finding['target']}" if "target" in finding else ""
        asset = f" / {json.dumps(finding['asset'], ensure_ascii=True)}" if "asset" in finding else ""
        lines.append(f"- {finding['app']}{target}{asset}: {finding['code']}")
    if not report["local_check"]["findings"]:
        lines.append("- No local declaration/path findings.")
    lines.append("\nOperational declarations (not verified):")
    for task in report["operational_tasks"]:
        lines.append(f"- {task['task']}: {task['declared_state']} / evidence path {task['evidence_path_state']}")
        lines.append(f"  Review: {task['action']}")
        lines.append(f"  {task['stop_if']}")
    for finding in report["operational_findings"]:
        lines.append(f"  FINDING {finding['task']}: {finding['code']}")
    lines.append("\nManual gates (always unresolved by this tool):")
    lines.extend(f"  MANUAL {gate['gate']}: {gate['description']}" for gate in report["manual_gates"])
    lines.append("\nNo evidence contents verified. Local workflow suggestions, not store requirements.")
    lines.append("Release approved: false. No builds, tests, rights verification, store eligibility, publication, transfers or rollback executed or approved.")
    return "\n".join(lines) + "\n"


def run(args, pipeline):
    try:
        root = pipeline.workspace_directory(args.workspace)
        apps = pipeline.read_manifest(root, args.manifest)
        checklist = parse_checklist(pipeline.read_json_manifest(root, args.checklist, "--checklist"), pipeline)
        app = select_release(apps, checklist, pipeline)
        report = report_checklist(root, checklist, app, pipeline)
    except pipeline.InvalidInput as error:
        print(f"Invalid input: {error}", file=sys.stderr)
        return 2
    output = (json.dumps(report, ensure_ascii=True, indent=2) + "\n"
              if args.output == "json" else as_text(report))
    try:
        sys.stdout.write(output)
        sys.stdout.flush()
    except OSError:
        # Avoid a repeated buffered stdout error on interpreter shutdown.
        try:
            stdout_fd = sys.stdout.fileno()
            null_fd = os.open(os.devnull, os.O_WRONLY)
            if stdout_fd != null_fd:
                try:
                    os.dup2(null_fd, stdout_fd)
                finally:
                    os.close(null_fd)
        except (OSError, ValueError, AttributeError):
            pass
        print("Could not write launch checklist report", file=sys.stderr)
        return 2
    return 1 if report["status"] == "findings" else 0
