"""Explicit local-only prototype starter; no build or store operation."""

from contextlib import ExitStack
import hashlib
import html
import json
import os
from pathlib import Path
import stat
import unicodedata


class ScaffoldError(ValueError):
    """An unsafe destination, missing template, or creation failure."""


_MAX_TEMPLATE_BYTES = 256 * 1024
_MAX_PARENT_ENTRIES = 20_000
_TEMPLATE_ROOT = Path(__file__).with_name("scaffold_templates")
_DIRECTORIES = ("assets", "evidence")


def _read_template(path):
    # Explicit, fixed paths within the trusted Kit source checkout; never
    # choose a template from user-supplied filenames or external services.
    try:
        info = path.lstat()
        if _unsafe_link(info) or not stat.S_ISREG(info.st_mode):
            raise ScaffoldError("scaffold template must be a regular local file")
        if info.st_size > _MAX_TEMPLATE_BYTES:
            raise ScaffoldError("a local scaffold template exceeds its size limit")
        flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0) | getattr(os, "O_BINARY", 0)
        fd = os.open(path, flags)
        with os.fdopen(fd, "rb") as handle:
            opened = os.fstat(handle.fileno())
            if (_unsafe_link(opened) or not stat.S_ISREG(opened.st_mode)
                    or (opened.st_dev, opened.st_ino) != (info.st_dev, info.st_ino)):
                raise ScaffoldError("scaffold template changed or is not a regular file")
            data = handle.read(_MAX_TEMPLATE_BYTES + 1)
    except OSError:
        raise ScaffoldError("could not read a required local scaffold template") from None
    if len(data) > _MAX_TEMPLATE_BYTES:
        raise ScaffoldError("a local scaffold template exceeds its size limit")
    return data


def build_files(destination, slug, name, kind, targets):
    """Construct all bytes before creating anything in the chosen workspace."""
    if kind not in {"productivity", "game"}:
        raise ScaffoldError("unsupported scaffold kind")
    variant = _TEMPLATE_ROOT / kind
    try:
        page = _read_template(variant / "index.html").decode("utf-8", errors="strict")
    except UnicodeError:
        raise ScaffoldError("scaffold HTML template must be UTF-8") from None
    if page.count("@@APP_NAME@@") != 2:
        raise ScaffoldError("scaffold HTML title placeholders are invalid")
    # Both placeholders are HTML text positions. This name is never inserted
    # into JavaScript, shell commands, CSS, a path or an HTML URL.
    page = page.replace("@@APP_NAME@@", html.escape(name, quote=True))
    target_list = sorted(targets)
    manifest = {
        "schema_version": 1,
        "apps": [{
            "slug": slug,
            "name": name,
            "kind": kind,
            "source_root": destination,
            "version": "0.1.0",
            "targets": target_list,
            "assets": [{
                "path": "assets/icon.svg",
                "provenance": "original",
                "license": "MIT",
                "evidence": "evidence/asset-rights.md",
                "review_state": "pending",
            }],
            "verification": {
                target: {"state": "not_run", "evidence": None}
                for target in target_list
            },
        }],
    }
    files = {
        "LICENSE": _read_template(_TEMPLATE_ROOT.parent.parent / "LICENSE"),
        "README.md": _read_template(variant / "README.md"),
        "index.html": page.encode("utf-8"),
        "app.js": _read_template(variant / "app.js"),
        "styles.css": _read_template(_TEMPLATE_ROOT / "styles.css"),
        "assets/icon.svg": _read_template(variant / "icon.svg"),
        "evidence/asset-rights.md": _read_template(_TEMPLATE_ROOT / "asset-rights.md"),
        "manifest.json": (json.dumps(manifest, ensure_ascii=False, indent=2) + "\n").encode("utf-8"),
    }
    return manifest, files


def _unsafe_link(st):
    flag = getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400)
    return stat.S_ISLNK(st.st_mode) or bool(getattr(st, "st_file_attributes", 0) & flag)


def _actual_directory(path):
    try:
        st = path.lstat()
    except OSError:
        raise ScaffoldError("scaffold parent must be an existing actual directory") from None
    if _unsafe_link(st) or not stat.S_ISDIR(st.st_mode):
        raise ScaffoldError("scaffold parent must not be a link, reparse point or non-directory")


def _fold(name):
    return unicodedata.normalize("NFC", name.casefold())


def _matching_child_names(parent, component):
    # Only inspect names in the explicitly selected ancestry/destination
    # parent. Refuse huge directories instead of claiming alias safety from
    # a partially inspected listing. Do not open sibling files.
    key = _fold(component)
    matches = []
    try:
        with os.scandir(parent) as entries:
            for count, entry in enumerate(entries, 1):
                if count > _MAX_PARENT_ENTRIES:
                    raise ScaffoldError("scaffold parent has too many entries for an unambiguous name check")
                if _fold(entry.name) == key:
                    matches.append(entry.name)
    except OSError:
        raise ScaffoldError("could not inspect the chosen scaffold parent") from None
    return matches


def validate_destination(root, relative):
    """Existing explicitly spelled parent, absent destination and no aliases.

    The caller already validated a portable relative path and its slug.
    Root and external ancestors are the caller's trusted boundary. This is
    not a sandbox for a concurrently renamed or hostile filesystem.
    """
    components = relative.split("/")
    if any(part.startswith(".") for part in components):
        raise ScaffoldError("scaffold destination must not use hidden path components")
    current = root
    _actual_directory(current)
    for part in components[:-1]:
        names = _matching_child_names(current, part)
        if len(names) != 1 or unicodedata.normalize("NFC", names[0]) != part:
            raise ScaffoldError("scaffold parent must exist with unambiguous exact spelling")
        current = current / part
        _actual_directory(current)
    leaf = components[-1]
    if _matching_child_names(current, leaf):
        raise ScaffoldError("scaffold destination already exists or has a case-insensitive name alias")
    dest = current / leaf
    try:
        dest.lstat()
    except FileNotFoundError:
        return dest
    except OSError:
        raise ScaffoldError("could not verify the new scaffold destination") from None
    raise ScaffoldError("scaffold destination must not exist")


def _write_data(stream, data):
    if stream.write(data) != len(data):
        raise OSError("incomplete local scaffold write")


def _file_order(files):
    # If a failure occurs after destination creation, do not present a new
    # manifest before the other starter files have been written.
    return sorted(files, key=lambda path: (path == "manifest.json", path))


def _dirfd_available():
    return (
        os.name == "posix"
        and hasattr(os, "O_DIRECTORY")
        and hasattr(os, "O_NOFOLLOW")
        and os.open in os.supports_dir_fd
        and os.mkdir in os.supports_dir_fd
    )


def _create_dirfd(root, relative, files):
    # POSIX defense in depth: walk actual directories using open descriptors,
    # never follow a symlink during directory opens, and create only exclusive
    # files beneath the new destination. A hostile concurrent directory
    # rename is still outside the trusted stationary-workspace contract.
    dir_flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    with ExitStack() as stack:
        def open_dir(path, parent=None):
            fd = os.open(path, dir_flags, dir_fd=parent)
            stack.callback(os.close, fd)
            info = os.fstat(fd)
            if _unsafe_link(info) or not stat.S_ISDIR(info.st_mode):
                raise ScaffoldError("scaffold directory changed during creation")
            return fd

        parent = open_dir(root)
        parts = relative.split("/")
        for part in parts[:-1]:
            parent = open_dir(part, parent)
        os.mkdir(parts[-1], dir_fd=parent)
        root_fd = open_dir(parts[-1], parent)
        folders = {"": root_fd}
        for name in _DIRECTORIES:
            os.mkdir(name, dir_fd=root_fd)
            folders[name] = open_dir(name, root_fd)
        flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | getattr(os, "O_BINARY", 0)
        for relative_file in _file_order(files):
            folder, _, filename = relative_file.rpartition("/")
            fd = os.open(filename, flags, 0o666, dir_fd=folders[folder])
            with os.fdopen(fd, "wb") as stream:
                _write_data(stream, files[relative_file])


def _create_portable(destination, files):
    # Windows / platforms without dir_fd support: use explicit lstat
    # preflight and exclusive creation. Never follow a known link/reparse
    # point. Require the same trusted, stationary-directory contract.
    destination.mkdir()
    _actual_directory(destination)
    for name in _DIRECTORIES:
        child = destination / name
        child.mkdir()
        _actual_directory(child)
    for relative_file in _file_order(files):
        path = destination.joinpath(*relative_file.split("/"))
        _actual_directory(destination)
        _actual_directory(path.parent)
        with path.open("xb") as stream:
            _write_data(stream, files[relative_file])


def create_project(root, relative, files):
    # Recheck the entire chosen parent immediately before creating anything.
    destination = validate_destination(root, relative)
    try:
        if _dirfd_available():
            _create_dirfd(root, relative, files)
        else:
            _create_portable(destination, files)
    except (OSError, ScaffoldError) as exc:
        # No automatic removal: on disk/permission failure or a concurrent
        # change, a partial newly created directory may remain. Preserve
        # all pre-existing files; never overwrite or recursively delete.
        raise ScaffoldError("scaffold creation did not complete; a partial new directory may remain; no automatic cleanup") from exc


def make_report(destination, slug, name, kind, targets, files, applied):
    return {
        "schema_version": 1,
        "command": "scaffold",
        "status": "created" if applied else "planned",
        "prototype": "offline_web",
        "destination": destination,
        "slug": slug,
        "name": name,
        "kind": kind,
        "intended_targets": sorted(targets),
        "manifest": destination + "/manifest.json",
        "native_verification": "not_run",
        "release_approved": False,
        "files": [
            {"path": path, "bytes": len(files[path]), "sha256": hashlib.sha256(files[path]).hexdigest()}
            for path in sorted(files)
        ],
    }


def as_text(report):
    safe = lambda s: json.dumps(s, ensure_ascii=True)
    lines = [
        f"K-Indie App Kit scaffold: {report['status']}",
        f"Destination: {safe(report['destination'])} | Kind: {report['kind']}",
        f"Name: {safe(report['name'])} | Intended native targets: {', '.join(report['intended_targets'])}",
        f"Manifest: {safe(report['manifest'])} | Files: {len(report['files'])}",
    ]
    for file in report["files"]:
        lines.append(f"- {safe(file['path'])}: {file['bytes']} bytes | sha256 {file['sha256']}")
    lines.append("Dry-run: no destination files created." if report["status"] == "planned"
                 else "Starter files created at the new destination; existing manifests unchanged.")
    lines.append("Offline web prototype only. Native verification not run. No build, store operation or release approval.")
    return "\n".join(lines) + "\n"
