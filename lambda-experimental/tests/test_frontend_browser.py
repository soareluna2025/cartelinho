"""Chromium tests for the Lambda mobile screens and real-data placeholders."""
import json
import re

from fastapi.testclient import TestClient
from playwright.sync_api import expect, sync_playwright

from backend.platform.api.app import app


def test_mobile_navigation_team_logos_and_match_sections():
    html = TestClient(app).get("/").text.replace(
        "<head>", '<head><base href="http://lambda.test/">', 1
    )
    west = [{"id": 100 + i, "name": f"West Team {i + 1}", "position": i + 1,
             "team_logo": f"https://cdn.example/west-{i}.png", "lambda": "1,35"}
            for i in range(15)]
    east = [{"id": 200 + i, "name": f"East Team {i + 1}", "position": i + 1,
             "team_logo": f"https://cdn.example/east-{i}.png", "lambda": "1,42"}
            for i in range(15)]

    def payload(path):
        if path == "/api/v1/mls/overview":
            return {"data": {"lambda_total": "2,71"}, "database": "connected_read_only"}
        if path == "/api/v1/mls/standings/west":
            return {"data": west, "database": "connected_read_only"}
        if path == "/api/v1/mls/standings/east":
            return {"data": east, "database": "connected_read_only"}
        match = re.fullmatch(r"/api/v1/mls/teams/(\d+)", path)
        if match:
            team_id = int(match.group(1))
            return {"data": {
                "team_id": team_id, "name": f"Team {team_id}",
                "team_logo": f"https://cdn.example/{team_id}.png", "lambda": "1,38",
                "schedule_message": None,
                "next_three": [{
                    "date": "08.12.2026 20:30", "opponent": "Opponent FC",
                    "opponent_id": 999, "opponent_logo": "https://cdn.example/999.png",
                    "venue": "Acasă", "lambda_team": "1,40",
                    "lambda_opponent": "1,21", "lambda_total": "2,61",
                }],
                "last_five": [{
                    "date": "07.12.2026", "opponent": "Past FC",
                    "opponent_id": 998, "opponent_logo": "https://cdn.example/998.png",
                    "venue": "Deplasare", "score": "1 : 2",
                    "lambda_team": "1,20", "lambda_opponent": "1,45",
                    "lambda_total": "2,65",
                }],
            }, "database": "connected_read_only", "fixtures_access": "available"}
        return {"data": {}, "database": "connected_read_only"}

    errors = []
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        page = browser.new_page()
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.route("http://lambda.test/api/v1/**", lambda route: route.fulfill(
            status=200, content_type="application/json",
            body=json.dumps(payload(route.request.url.split("lambda.test", 1)[-1])),
        ))
        page.set_content(html, wait_until="domcontentloaded")
        page.get_by_role("button", name="Intră în Lambda").click()
        expect(page.locator("#home")).to_be_visible()
        expect(page.locator("#home button.card")).to_have_count(1)
        page.locator("#openMls").click()
        expect(page.locator("#mls")).to_be_visible()
        expect(page.locator("#leagueLambda")).to_have_text("2,71")

        page.locator('[data-conference="west"]').click()
        expect(page.locator("#conferenceTitle")).to_have_text("MLS Vest")
        expect(page.locator("#teams button.team")).to_have_count(15)
        expect(page.locator("#teams button.team img").first).to_have_attribute(
            "src", "https://cdn.example/west-0.png"
        )
        page.locator("#teams button.team").first.click()
        expect(page.locator("#team")).to_be_visible()
        expect(page.locator("#teamName")).to_have_text("Team 100")
        expect(page.get_by_text("Următoarele 3 meciuri")).to_be_visible()
        expect(page.get_by_text("Ultimele 5 meciuri")).to_be_visible()
        expect(page.get_by_text("08.12.2026 20:30")).to_be_visible()
        expect(page.get_by_text("Opponent FC")).to_be_visible()
        expect(page.get_by_text("07.12.2026")).to_be_visible()
        expect(page.get_by_text("1 : 2")).to_be_visible()
        page.locator("#teamBack").click()
        expect(page.locator("#conference")).to_be_visible()

        page.locator("#conference .back").click()
        expect(page.locator("#mls")).to_be_visible()
        page.locator('[data-conference="east"]').click()
        expect(page.locator("#teams button.team")).to_have_count(15)
        page.locator("#teams button.team").last.click()
        expect(page.locator("#teamName")).to_have_text("Team 214")
        assert errors == []
        browser.close()


def test_no_schedule_uses_exact_unavailable_message():
    html = TestClient(app).get("/").text.replace(
        "<head>", '<head><base href="http://lambda.test/">', 1
    )

    def payload(path):
        if path == "/api/v1/mls/overview":
            return {"data": {"lambda_total": "—"}, "database": "connected_read_only"}
        if path == "/api/v1/mls/standings/west":
            return {"data": [{"id": 1, "name": "No Schedule FC", "position": 1,
                              "team_logo": None, "lambda": "—"}],
                    "database": "connected_read_only"}
        if path == "/api/v1/mls/teams/1":
            return {"data": {"name": "No Schedule FC", "team_logo": None,
                             "lambda": "—", "next_three": [],
                             "schedule_message": "Programul nu este disponibil încă",
                             "last_five": []}, "database": "connected_read_only"}
        return {"data": {}, "database": "connected_read_only"}

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        page = browser.new_page()
        page.route("http://lambda.test/api/v1/**", lambda route: route.fulfill(
            status=200, content_type="application/json",
            body=json.dumps(payload(route.request.url.split("lambda.test", 1)[-1])),
        ))
        page.set_content(html, wait_until="domcontentloaded")
        page.locator("#enterLambda").click()
        page.locator("#openMls").click()
        page.locator('[data-conference="west"]').click()
        page.locator("#teams button.team").click()
        expect(page.get_by_text("Programul nu este disponibil încă")).to_be_visible()
        browser.close()
