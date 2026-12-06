"""Chromium interaction tests for the MLS West/East mobile screens."""
import json
import re

from fastapi.testclient import TestClient
from playwright.sync_api import expect, sync_playwright

from backend.platform.api.app import app


def _page(playwright, html, api_payloads, js_errors):
    browser = playwright.chromium.launch()
    page = browser.new_page()
    page.on("pageerror", lambda error: js_errors.append(str(error)))
    page.route(
        "http://lambda.test/api/v1/**",
        lambda route: route.fulfill(
            status=200,
            content_type="application/json",
            body=json.dumps(
                api_payloads(route.request.url.split("lambda.test", 1)[-1]),
                ensure_ascii=False,
            ),
        ),
    )
    page.set_content(html, wait_until="domcontentloaded")
    return browser, page


def test_all_conference_team_buttons_and_navigation_work_in_chromium():
    html = TestClient(app).get("/").text
    html = html.replace("<head>", '<head><base href="http://lambda.test/">', 1)
    teams_west = [
        {"id": 100 + i, "name": f"West Test Team {i + 1}", "position": i + 1}
        for i in range(15)
    ]
    teams_east = [
        {"id": 200 + i, "name": f"East Test Team {i + 1}", "position": i + 1}
        for i in range(15)
    ]

    def payload(path):
        if path == "/api/v1/mls/overview":
            return {"data": {"lambda_total": "—"}, "database": "connected_read_only"}
        if path == "/api/v1/mls/standings/west":
            return {"data": teams_west, "database": "connected_read_only"}
        if path == "/api/v1/mls/standings/east":
            return {"data": teams_east, "database": "connected_read_only"}
        match = re.fullmatch(r"/api/v1/mls/teams/(\d+)", path)
        if match:
            team_id = int(match.group(1))
            return {
                "data": {
                    "team_id": team_id,
                    "name": f"Team {team_id}",
                    "lambda": "—",
                    "lambda_total": "—",
                    "last_five": [{
                        "date": "01.12.2026",
                        "opponent": "Opponent FC",
                        "venue": "Acasă",
                        "score": "2 : 1",
                        "lambda": "—",
                    }],
                },
                "database": "connected_read_only",
            }
        return {"data": {}, "database": "connected_read_only"}

    js_errors = []
    with sync_playwright() as playwright:
        browser, page = _page(playwright, html, payload, js_errors)

        page.get_by_role("button", name="Intră în Lambda").click()
        expect(page.locator("#home")).to_be_visible()
        expect(page.locator("#home button.card")).to_have_count(1)

        page.get_by_role("button", name="Major League Soccer (MLS)").click()
        expect(page.locator("#mls")).to_be_visible()
        expect(page.locator("#mls button.card")).to_have_count(2)

        # Press every West team card and verify the team detail and back action.
        page.locator("#mls button.card").nth(0).click()
        expect(page.locator("#conferenceTitle")).to_have_text("MLS Vest")
        expect(page.locator("#teams button.team")).to_have_count(15)
        for index in range(15):
            page.locator("#teams button.team").nth(index).click()
            expect(page.locator("#team")).to_be_visible()
            expect(page.locator("#teamName")).to_have_text(f"West Test Team {index + 1}")
            expect(page.get_by_text("01.12.2026")).to_be_visible()
            expect(page.get_by_text("Opponent FC")).to_be_visible()
            expect(page.get_by_text("2 : 1")).to_be_visible()
            expect(page.locator("#teamLambdaTotal")).to_contain_text("—")
            page.locator("#team .back").click()
            expect(page.locator("#conference")).to_be_visible()

        page.locator("#conference .back").click()
        expect(page.locator("#mls")).to_be_visible()

        # Press every East team card and verify the team detail and back action.
        page.locator("#mls button.card").nth(1).click()
        expect(page.locator("#conferenceTitle")).to_have_text("MLS Est")
        expect(page.locator("#teams button.team")).to_have_count(15)
        for index in range(15):
            page.locator("#teams button.team").nth(index).click()
            expect(page.locator("#team")).to_be_visible()
            expect(page.locator("#teamName")).to_have_text(f"East Test Team {index + 1}")
            page.locator("#team .back").click()
            expect(page.locator("#conference")).to_be_visible()

        page.locator("#conference .back").click()
        expect(page.locator("#mls")).to_be_visible()
        page.locator("#mls .back").click()
        expect(page.locator("#home")).to_be_visible()
        page.locator("#home .back").click()
        expect(page.locator("#splash")).to_be_visible()

        assert js_errors == []
        browser.close()


def test_database_unavailable_message_is_visible_in_browser():
    html = TestClient(app).get("/").text
    html = html.replace("<head>", '<head><base href="http://lambda.test/">', 1)

    def payload(path):
        if path == "/api/v1/mls/overview":
            return {"data": {"lambda_total": "—"}, "database": "unavailable"}
        if path == "/api/v1/mls/standings/west":
            return {"data": [], "lambda": "—", "database": "unavailable"}
        return {"data": {}, "database": "unavailable"}

    js_errors = []
    with sync_playwright() as playwright:
        browser, page = _page(playwright, html, payload, js_errors)
        page.get_by_role("button", name="Intră în Lambda").click()
        page.get_by_role("button", name="Major League Soccer (MLS)").click()
        expect(page.get_by_text("Datele nu sunt disponibile momentan.")).to_be_visible()
        page.locator("#mls button.card").nth(0).click()
        expect(page.get_by_text("Datele clasamentului nu sunt disponibile momentan.")).to_be_visible()
        assert js_errors == []
        browser.close()
