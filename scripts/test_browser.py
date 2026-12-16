"""Browser integration checks: real local 3MF flow; AI calls are mocked.

Start the workstation first, then run:
    python scripts/test_browser.py --url http://127.0.0.1:8765

Requires Playwright and Chromium. No real OpenAI API Key is used or requested.
"""
from __future__ import annotations

import argparse
import base64
import json
import zipfile
from pathlib import Path
from urllib.parse import urlsplit

from playwright.sync_api import expect, sync_playwright


ROOT = Path(__file__).resolve().parents[1]


def run(url: str, source: Path, output: Path, browser_executable: str | None = None) -> dict:
    output.mkdir(parents=True, exist_ok=True)
    image_url = "data:image/png;base64," + base64.b64encode(source.read_bytes()).decode()
    api_records = []
    local_records = []
    errors = []
    checks = []
    key_a = "browser-test-placeholder-A-not-a-real-key"
    key_b = "browser-test-placeholder-B-not-a-real-key"
    progress = {"status": "running", "scope": "real local recognition/3MF; mocked AI UI contract; no paid API call",
                "fixture": source.name, "checks": checks, "passed": 0,
                "real_api_generation_tested": False}
    report_path = output / "browser_checks.json"
    report_path.write_text(json.dumps(progress, ensure_ascii=False, indent=2), encoding="utf-8")

    def passed(name: str) -> None:
        checks.append({"check": name, "status": "pass"})
        progress["passed"] = len(checks)
        report_path.write_text(json.dumps(progress, ensure_ascii=False, indent=2), encoding="utf-8")

    def mock_ai(route) -> None:
        request = route.request
        path = urlsplit(request.url).path
        body = request.post_data_json
        headers = request.all_headers()
        api_records.append({"path": path, "key": headers.get("x-openai-key"),
                            "session": headers.get("x-studio-session")})
        if path == "/ai/check":
            response = {"ok": True, "model": body["model"], "generation_tested": False}
        else:
            response = {"image": image_url, "model": body["model"]}
        route.fulfill(status=200, content_type="application/json", body=json.dumps(response))

    def record_local(request) -> None:
        path = urlsplit(request.url).path
        if path in {"/recognize", "/generate"}:
            headers = request.all_headers()
            local_records.append({"path": path, "has_api_key": "x-openai-key" in headers,
                                  "session": headers.get("x-studio-session"),
                                  "body": request.post_data_json})

    with sync_playwright() as p:
        launch_options = {"executable_path": browser_executable} if browser_executable else {}
        browser = p.chromium.launch(
            headless=True,
            args=["--no-sandbox", "--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader"],
            **launch_options,
        )
        context = browser.new_context(viewport={"width": 1440, "height": 1180}, accept_downloads=True)
        context.route("**/ai/check", mock_ai)
        context.route("**/ai/redesign", mock_ai)
        page = context.new_page()
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.on("request", record_local)
        page.goto(url, wait_until="networkidle")
        page.set_default_timeout(120_000)
        expect(page.locator("#apiKey")).to_have_value("")
        expect(page.locator("#apiKey")).to_have_attribute("type", "password")
        expect(page.locator("#go")).to_be_disabled()
        expect(page.locator("#redesign")).to_be_disabled()
        passed("initial_no_key_and_no_automatic_api_request")

        page.locator("#upload").set_input_files(str(source))
        expect(page.locator("#recognize")).to_be_enabled()
        page.locator("#colors").select_option("1")
        page.locator("#recognize").click()
        expect(page.locator("#svgSave")).to_be_enabled()
        expect(page.locator("#flat")).to_be_visible()
        assert len(api_records) == 0
        assert local_records[-1]["body"]["fill_white"] == "auto"
        passed("real_local_recognition_without_api_key")

        page.locator("#apiKey").fill(key_a)
        page.locator("#showKey").click()
        expect(page.locator("#apiKey")).to_have_attribute("type", "text")
        page.locator("#showKey").click()
        expect(page.locator("#apiKey")).to_have_attribute("type", "password")
        passed("key_show_and_hide")

        page.locator("#go").click()
        expect(page.locator("#save")).to_be_enabled()
        generate = next(record for record in local_records if record["path"] == "/generate")
        assert set(generate["body"]) == {"master_id", "layers"}
        assert not any(record["has_api_key"] for record in local_records)
        assert len({record["session"] for record in local_records}) == 1
        with page.expect_download() as download_info:
            page.locator("#save").click()
        downloaded = download_info.value
        assert downloaded.suggested_filename.endswith(".3mf")
        with zipfile.ZipFile(downloaded.path()) as archive:
            assert archive.testzip() is None
            assert "[Content_Types].xml" in archive.namelist()
            assert "3D/3dmodel.model" in archive.namelist()
        passed("real_3mf_download_uses_master_only_and_omits_api_key")

        page.locator("#plates").click()
        expect(page.locator("#plates")).to_have_attribute("aria-pressed", "true")
        page.locator("#assembly").click()
        expect(page.locator("#assembly")).to_have_attribute("aria-pressed", "true")
        passed("assembly_and_plate_view_switches")

        page.locator("#clearKey").click()
        expect(page.locator("#apiKey")).to_have_value("")
        expect(page.locator("#save")).to_be_enabled()
        page.evaluate("window.scrollTo(0, 0)")
        page.screenshot(path=str(output / "ui-preview.png"), full_page=True)
        passed("clear_key_preserves_local_results")

        page.locator("#width").fill("32")
        expect(page.locator("#save")).to_be_disabled()
        expect(page.locator("#svgSave")).to_be_disabled()
        expect(page.locator("#flat")).to_be_hidden()
        passed("parameter_change_invalidates_master_and_downloads")

        page.locator("#apiKey").fill(key_a)
        page.locator("#checkKey").click()
        expect(page.locator("#keyBadge")).to_have_text("连接已检查")
        assert api_records[-1]["path"] == "/ai/check"
        assert api_records[-1]["key"] == key_a
        passed("mock_connection_check_carries_request_key")

        page.locator("#redesign").click()
        expect(page.locator("#designReview")).to_be_visible()
        expect(page.locator("#approved")).not_to_be_checked()
        expect(page.locator("#go")).to_be_disabled()
        assert api_records[-1]["path"] == "/ai/redesign"
        assert api_records[-1]["key"] == key_a
        page.locator("#approved").check()
        expect(page.locator("#go")).to_be_enabled()
        page.locator("#toggleSource").click()
        expect(page.locator("#sourceBadge")).to_have_text("使用原图")
        expect(page.locator("#design")).to_be_visible()
        expect(page.locator("#go")).to_be_enabled()
        page.locator("#toggleSource").click()
        expect(page.locator("#go")).to_be_disabled()
        passed("mock_ai_design_requires_confirmation_and_source_switch_is_explicit")

        second = context.new_page()
        second.on("pageerror", lambda error: errors.append(str(error)))
        second.goto(url, wait_until="networkidle")
        expect(second.locator("#apiKey")).to_have_value("")
        second.locator("#apiKey").fill(key_b)
        second.locator("#checkKey").click()
        expect(second.locator("#keyBadge")).to_have_text("连接已检查")
        assert api_records[-1]["key"] == key_b
        assert api_records[-1]["session"] != api_records[0]["session"]
        assert page.locator("#apiKey").input_value() == key_a
        assert page.evaluate("localStorage.length + sessionStorage.length") == 0
        assert second.evaluate("localStorage.length + sessionStorage.length") == 0
        passed("tabs_have_separate_keys_and_sessions_without_browser_storage")
        second.close()

        page.reload(wait_until="networkidle")
        expect(page.locator("#apiKey")).to_have_value("")
        expect(page.locator("#save")).to_be_disabled()
        passed("refresh_drops_key_and_previous_downloads")

        page.set_viewport_size({"width": 390, "height": 844})
        page.evaluate("window.scrollTo(0, 0)")
        assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth"), "mobile horizontal overflow"
        page.screenshot(path=str(output / "ui-mobile.png"), full_page=False)
        passed("mobile_390px_without_horizontal_overflow")
        assert not errors, errors
        passed("no_browser_javascript_errors")
        browser.close()

    return {"status": "pass", "scope": "real local recognition/3MF; mocked AI UI contract; no paid API call",
            "fixture": source.name, "checks": checks, "passed": len(checks),
            "browser_errors": errors,
            "ai_routes_mocked": ["/ai/check", "/ai/redesign"],
            "real_api_generation_tested": False,
            "screenshots": ["ui-preview.png", "ui-mobile.png"]}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", default="http://127.0.0.1:8765")
    parser.add_argument("--image", type=Path, default=ROOT / "tests/fixtures/heart_flat.png")
    parser.add_argument("--output", type=Path, default=ROOT / "reports")
    parser.add_argument("--browser-executable", help="Optional existing Chromium executable; default uses Playwright's bundled browser")
    args = parser.parse_args()
    report_path = args.output / "browser_checks.json"
    try:
        report = run(args.url, args.image, args.output, args.browser_executable)
        report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        print(json.dumps({"passed": report["passed"], "real_api_generation_tested": False}, ensure_ascii=False))
    except Exception as error:
        args.output.mkdir(parents=True, exist_ok=True)
        report = json.loads(report_path.read_text(encoding="utf-8")) if report_path.exists() else {"checks": [], "passed": 0}
        message = str(error)
        blocked = any(marker in message for marker in ["BrowserType.launch", "Executable doesn't exist"])
        report.update(status="blocked" if blocked else "failed", error_type=type(error).__name__,
                      reason=message[:700], real_api_generation_tested=False,
                      screenshots=[])
        report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        raise
