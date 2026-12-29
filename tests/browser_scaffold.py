"""Optional real browser smoke against fresh local scaffold outputs.

Requires a caller-provided already-installed Playwright Python package and
Chromium executable. No installation, browser download, server or external
site is invoked by this script.
"""

import argparse
import json
from pathlib import Path
import subprocess
import sys
import tempfile

REPO = Path(__file__).resolve().parents[1]


def create(root, kind, slug, name):
    result = subprocess.run([
        sys.executable, "-B", "-m", "kindie_kit", "scaffold",
        "--workspace", str(root), "--destination", slug, "--kind", kind,
        "--name", name, "--target", "android", "--apply", "--output", "json",
    ], cwd=REPO, capture_output=True, timeout=20)
    if result.returncode != 0 or result.stderr:
        raise RuntimeError(f"Scaffold failed for {kind}: {result.stderr!r}")
    report = json.loads(result.stdout)
    assert report["status"] == "created" and report["release_approved"] is False
    return root / slug


def snapshot(root):
    import hashlib
    return {
        path.relative_to(root).as_posix(): (hashlib.sha256(path.read_bytes()).hexdigest(), path.stat().st_mtime_ns)
        for path in root.rglob("*") if path.is_file()
    }


def local_page(browser, directory, width):
    context = browser.new_context(viewport={"width": width, "height": 760}, offline=True)
    # The prototypes use file:// assets only; abort external network routes
    # even in the optional local browser test.
    context.route("http://**/*", lambda route: route.abort())
    context.route("https://**/*", lambda route: route.abort())
    page = context.new_page()
    errors = []
    requests = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.on("console", lambda message: errors.append(message.text) if message.type == "error" else None)
    page.on("request", lambda request: requests.append(request.url))
    page.goto((directory / "index.html").as_uri(), wait_until="load")
    return context, page, errors, requests


def layout(page):
    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
    assert page.locator("header img").evaluate("(img) => img.complete && img.naturalWidth > 0")
    # Check that the actual local style resource, not just bare HTML, loaded.
    assert page.locator("main").evaluate("(el) => getComputedStyle(el).maxWidth") == "650px"


def finish(errors, requests):
    assert not errors, errors
    assert requests and all(url.startswith("file:") for url in requests), requests
    return len(requests)


def productivity(browser, directory, title, width):
    context, page, errors, requests = local_page(browser, directory, width)
    try:
        assert page.title() == title
        assert page.locator("h1").text_content() == title
        assert page.locator("h1 b").count() == 0
        layout(page)
        field = page.locator("#task-input")
        listing = page.locator("#task-list")
        status = page.locator("#task-status")
        assert status.text_content() == "완료 0 / 0"
        field.fill("프로토타입 테스트")
        field.press("Enter")
        assert status.text_content() == "완료 0 / 1"
        first = listing.get_by_role("checkbox", name="프로토타입 테스트")
        assert listing.locator("label").first.evaluate("(el) => el.getBoundingClientRect().height") >= 44
        first.focus()
        first.press("Space")
        assert first.is_checked()
        assert status.text_content() == "완료 1 / 1"
        field.fill("<b>문자 데이터</b>")
        field.press("Enter")
        assert listing.locator("b").count() == 0
        assert listing.get_by_role("checkbox", name="<b>문자 데이터</b>").count() == 1
        remove = listing.get_by_role("button", name="삭제: <b>문자 데이터</b>")
        remove.focus()
        remove.press("Enter")
        assert status.text_content() == "완료 1 / 1"
        clear = page.locator("#clear-completed")
        clear.focus()
        clear.press("Space")
        assert status.text_content() == "완료 0 / 0"
        assert listing.locator("li").count() == 0 and page.locator("#empty").is_visible()
        assert page.evaluate("document.activeElement.id") == "task-input"
        field.fill("가" * 80)
        field.press("Enter")
        assert listing.locator("li").count() == 1
        layout(page)
        page.reload(wait_until="load")
        assert status.text_content() == "완료 0 / 0"
        assert listing.locator("li").count() == 0
        layout(page)
        return {"kind": "productivity", "width": width, "local_requests": finish(errors, requests)}
    finally:
        context.close()


def game(browser, directory, title, width):
    context, page, errors, requests = local_page(browser, directory, width)
    try:
        assert page.title() == title
        layout(page)
        cells = page.locator(".cell")
        moves = page.locator("#moves")
        remaining = page.locator("#remaining")
        assert cells.count() == 9
        assert moves.text_content() == "0" and remaining.text_content() == "3"
        assert page.locator('.cell[aria-pressed="true"]').count() == 3
        sizes = cells.evaluate_all("(list) => list.map(el => [el.getBoundingClientRect().width, el.getBoundingClientRect().height])")
        assert min(min(pair) for pair in sizes) >= 44
        assert cells.nth(0).get_attribute("aria-label") == "1행 1열, 켜짐"
        cells.nth(0).focus()
        page.keyboard.press("ArrowLeft")
        assert page.evaluate("document.activeElement.dataset.cell") == "0"
        page.keyboard.press("Space")
        page.keyboard.press("ArrowRight")
        page.keyboard.press("ArrowDown")
        assert page.evaluate("document.activeElement.dataset.cell") == "4"
        page.keyboard.press("Enter")
        page.keyboard.press("ArrowRight")
        page.keyboard.press("ArrowDown")
        assert page.evaluate("document.activeElement.dataset.cell") == "8"
        page.keyboard.press("Space")
        assert moves.text_content() == "3" and remaining.text_content() == "0"
        assert page.locator("#game-status").text_content() == "3회 이동으로 성공했어요!"
        assert page.locator('.cell[aria-disabled="true"]').count() == 9
        page.keyboard.press("Enter")
        assert moves.text_content() == "3"
        reset = page.locator("#reset")
        reset.focus()
        reset.press("Space")
        assert moves.text_content() == "0" and remaining.text_content() == "3"
        assert page.evaluate("document.activeElement.dataset.cell") == "0"
        assert page.locator('.cell[aria-disabled="false"]').count() == 9
        layout(page)
        return {
            "kind": "game", "width": width, "min_cell_px": min(min(pair) for pair in sizes),
            "local_requests": finish(errors, requests),
        }
    finally:
        context.close()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--chromium", required=True, help="Path to an already-installed Chromium executable")
    args = parser.parse_args()
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        raise SystemExit("Optional browser smoke needs an already-installed Playwright package") from None
    chromium = Path(args.chromium)
    if not chromium.is_file():
        raise SystemExit("Provide an existing local Chromium executable")
    with tempfile.TemporaryDirectory(prefix="kindie-browser-smoke-") as temp:
        root = Path(temp)
        focus_title = "오늘 <b>할 일</b> & 집중"
        grid_title = "별빛 격자"
        focus = create(root, "productivity", "focus-demo", focus_title)
        grid = create(root, "game", "grid-demo", grid_title)
        before = snapshot(root)
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(
                executable_path=str(chromium.resolve()), headless=True,
                args=["--disable-background-networking"],
            )
            try:
                result = []
                for width in (320, 1280):
                    result.append(productivity(browser, focus, focus_title, width))
                    result.append(game(browser, grid, grid_title, width))
                print(json.dumps({"browser": browser.version, "results": result,
                                  "scope": "local web prototypes only, not native or store validation"}, ensure_ascii=True))
            finally:
                browser.close()
        assert snapshot(root) == before, "browser smoke modified generated source files"


if __name__ == "__main__":
    main()
