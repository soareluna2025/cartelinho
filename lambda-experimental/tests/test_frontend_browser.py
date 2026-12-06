"""Chromium interaction test for every MLS navigation button."""
import json

from fastapi.testclient import TestClient
from playwright.sync_api import expect, sync_playwright

from backend.platform.api.app import app


def test_all_dashboard_buttons_work_in_real_browser():
    html = TestClient(app).get("/").text
    html = html.replace("<head>", '<head><base href="http://lambda.test/">', 1)

    fixtures = {
        "/api/v1/mls/overview": {
            "data": {"lambda_total": "—", "sections": [
                {"id": "west"}, {"id": "east"}
            ]},
            "database": "connected_read_only",
        },
        "/api/v1/mls/standings/west": {
            "data": [{"id": 101, "name": "West Test FC", "position": 1}],
            "database": "connected_read_only",
        },
        "/api/v1/mls/standings/east": {
            "data": [{"id": 201, "name": "East Test FC", "position": 1}],
            "database": "connected_read_only",
        },
        "/api/v1/mls/teams/101": {
            "data": {
                "team_id": 101, "name": "West Test FC", "lambda": "—",
                "lambda_total": "—",
                "last_five": [{
                    "date": "01.12.2026", "opponent": "Opponent FC",
                    "venue": "Acasă", "score": "2 : 1", "lambda": "—"
                }]
            },
            "database": "connected_read_only",
        },
    }

    js_errors = []
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        page = browser.new_page()
        page.on("pageerror", lambda error: js_errors.append(str(error)))

        def api_stub(route):
            path = route.request.url.split("lambda.test", 1)[-1]
            payload = fixtures.get(path, {"data": {}})
            route.fulfill(
                status=200,
                content_type="application/json",
                body=json.dumps(payload, ensure_ascii=False),
            )

        page.route("http://lambda.test/api/v1/**", api_stub)
        page.set_content(html, wait_until="domcontentloaded")

        # Splash -> league list -> MLS.
        page.get_by_role("button", name="Intră în Lambda").click()
        expect(page.locator("#home")).to_be_visible()
        expect(page.locator("#home button.card")).to_have_count(1)
        page.get_by_role("button", name="Major League Soccer (MLS)").click()
        expect(page.locator("#mls")).to_be_visible()
        expect(page.locator("#mls button.card")).to_have_count(2)

        # West -> team detail -> conference -> MLS.
        page.locator("#mls button.card").nth(0).click()
        expect(page.locator("#conference")).to_be_visible()
        page.get_by_role("button", name="West Test FC").click()
        expect(page.locator("#team")).to_be_visible()
        expect(page.get_by_text("Opponent FC")).to_be_visible()
        expect(page.get_by_text("01.12.2026")).to_be_visible()
        expect(page.get_by_text("2 : 1")).to_be_visible()
        page.locator("#team .back").click()
        expect(page.locator("#conference")).to_be_visible()
        page.locator("#conference .back").click()
        expect(page.locator("#mls")).to_be_visible()

        # East -> its team card -> back.
        page.locator("#mls button.card").nth(1).click()
        expect(page.locator("#conferenceTitle")).to_have_text("MLS Est")
        expect(page.get_by_role("button", name="East Test FC")).to_be_visible()
        page.locator("#conference .back").click()
        expect(page.locator("#mls")).to_be_visible()

        # Back buttons to league list and splash.
        page.locator("#mls .back").click()
        expect(page.locator("#home")).to_be_visible()
        page.locator("#home .back").click()
        expect(page.locator("#splash")).to_be_visible()

        assert js_errors == []
        browser.close()
