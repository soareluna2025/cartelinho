"""Real Chromium journey tests at the requested 390px mobile viewport."""
import json
import re
from datetime import datetime, timezone
from pathlib import Path

from fastapi.testclient import TestClient
from playwright.sync_api import expect, sync_playwright

from backend.platform.api.app import app


def test_mobile_usa_expand_conferences_team_and_screenshots():
    html = TestClient(app).get("/").text.replace(
        "<head>", '<head><base href="http://lambda.test/">', 1
    )
    west = [{"id": 100 + i, "name": ("Very Long Franchise Name That Must Not Wrap" if i == 0 else f"West Team {i + 1}"), "position": i + 1,
             "team_logo": f"https://cdn.example/west-{i}.png", "lambda": "1,35"}
            for i in range(15)]
    east = [{"id": 200 + i, "name": f"East Team {i + 1}", "position": i + 1,
             "team_logo": f"https://cdn.example/east-{i}.png", "lambda": "1,42"}
            for i in range(15)]

    def payload(path):
        if path == "/api/v1/mls/overview":
            return {"data": {
                     "lambda_total": "2,71",
                     "historical_goals_12m": {
                         "matches": 600, "home_goals_per_match": 1.52,
                         "away_goals_per_match": 1.19, "total_goals_per_match": 2.71,
                     },
                     "forecast_lambda_30d": {
                         "status": "available", "future_fixtures": 12, "matches_with_snapshot": 10,
                         "lambda_home": 1.65, "lambda_away": 1.19, "lambda_total": 2.84,
                     },
                     "last_sync_success_at": datetime.now(timezone.utc).isoformat(),
                     "last_calibration_at": "2026-12-08T04:00:00+00:00",
                     "last_calibration_status": "success", "calibration_has_candidate": False,
                     "sections": [
                {"id": "west", "name": "MLS Vest", "group_name": "Western Conference", "available": True},
                {"id": "east", "name": "MLS Est", "group_name": "Eastern Conference", "available": True},
            ]}, "database": "connected_read_only"}
        if path == "/api/v1/mls/standings/all":
            return {"data": [{"id": 300 + i, "name": f"Lambda Team {i + 1}", "position": i + 1,
                              "team_logo": f"https://cdn.example/lambda-{i}.png", "lambda": f"{2.50 - i * 0.04:.2f}"}
                             for i in range(30)], "database": "connected_read_only"}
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
                    "fixture_id": 9002, "date": "08.12.2026 20:30", "opponent": "Opponent FC",
                    "opponent_id": 999, "opponent_logo": "https://cdn.example/999.png",
                    "venue": "Acasă", "lambda_team": "1,40",
                    "lambda_opponent": "1,21", "lambda_total": "2,61", "lambda_source": "calculat",
                }],
                "last_five": [{
                    "fixture_id": 9001, "date": "07.12.2026", "opponent": "Past FC",
                    "opponent_id": 998, "opponent_logo": "https://cdn.example/998.png",
                    "venue": "Deplasare", "score": "1 : 2",
                    "lambda_team": "—", "lambda_opponent": "—",
                    "lambda_total": "—", "lambda_source": "retroactiv",
                }],
            }, "database": "connected_read_only", "fixtures_access": "available"}
        if path == "/api/v1/mls/matches/9001":
            return {"data": {
                "fixture_id": 9001, "status": "FT", "status_label": "TERMINAT",
                "home": {"id": 998, "name": "Past FC", "logo": "https://cdn.example/998.png"},
                "away": {"id": 100, "name": "Team 100", "logo": "https://cdn.example/100.png"},
                "score": {"home": 2, "away": 1}, "half_time": {"home": 1, "away": 0},
                "date": "07.12.2026 21:00", "date_label": "07.12.2026",
                "lambda": {"home": 1.41, "away": 1.52, "total": 2.93,
                           "formula_version": "hidden-formula-version"},
                "stadium": {"name": "Example Stadium", "city": "San Diego"},
                "referee": "Example Referee",
                "events": [
                    {"side": "home", "minute": "12'", "kind": "goal",
                     "player": "Home Scorer", "assist": "Home Assist"},
                    {"side": "away", "minute": "31'", "kind": "yellow_card",
                     "player": "Away Player"},
                    {"side": "home", "minute": "44'", "kind": "penalty",
                     "player": "Penalty Taker"},
                    {"side": "home", "minute": "58'", "kind": "substitution",
                     "player": "Outgoing Player", "assist": "Incoming Player"},
                    {"side": "away", "minute": "67'", "kind": "own_goal",
                     "player": "Own Goal Player"},
                    {"side": "away", "minute": "120'", "kind": "shootout",
                     "player": "Away Penalty"},
                ],
                "statistics": {
                    "home": {"ball_possession": "57%", "shots_total": 14, "shots_on_goal": 4},
                    "away": {"ball_possession": "43%", "shots_total": 11, "shots_on_goal": 6},
                },
                "xg": {
                    "match_stats": {"home": 1.32, "away": 1.88},
                    "asa": {"home": 1.45, "away": 1.61},
                },
            }, "database": "connected_read_only"}
        if path == "/api/v1/mls/matches/9002":
            return {"data": {
                "fixture_id": 9002, "status": "NS", "status_label": "PROGRAMAT",
                "home": {"id": 100, "name": "Team 100", "logo": "https://cdn.example/100.png"},
                "away": {"id": 999, "name": "Opponent FC", "logo": "https://cdn.example/999.png"},
                "kickoff_time": "20:30", "date_label": "08.12.2026",
                "stadium": {"name": "Future Stadium", "city": "San Diego"},
                "form": {"home_team": [], "away_team": [],
                         "head_to_head": [{"date": "01.08.2026", "home": "Team 100",
                                           "away": "Opponent FC", "score": "1 : 1"}]},
            }, "database": "connected_read_only"}
        return {"data": {}, "database": "connected_read_only"}

    artifacts = Path("artifacts")
    artifacts.mkdir(exist_ok=True)
    errors = []
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        page = browser.new_page(viewport={"width": 390, "height": 844}, device_scale_factor=1)
        page.on("pageerror", lambda error: errors.append(str(error)))
        browser_now_ms = int(datetime.now(timezone.utc).timestamp() * 1000)
        page.add_init_script(f"Date.now = () => {browser_now_ms};")
        page.route("http://lambda.test/api/v1/**", lambda route: route.fulfill(
            status=200, content_type="application/json",
            body=json.dumps(payload(route.request.url.split("lambda.test", 1)[-1])),
        ))
        page.route("https://cdn.example/**", lambda route: route.fulfill(
            status=200, content_type="image/svg+xml",
            body='<svg xmlns="http://www.w3.org/2000/svg" width="72" height="72" viewBox="0 0 72 72"><circle cx="36" cy="36" r="31" fill="#162035" stroke="#00d4a8" stroke-width="3"/><path d="M36 13 L45 36 L36 59 L27 36 Z" fill="#00d4a8"/><text x="36" y="41" text-anchor="middle" font-size="12" font-weight="bold" fill="#ffffff">MLS</text></svg>',
        ))
        page.set_content(html, wait_until="domcontentloaded")
        expect(page.locator("#bottomNav")).to_have_count(0)
        page.screenshot(path=str(artifacts / "01-splash-390x844.png"), full_page=False)
        page.get_by_role("button", name="Intră în Lambda").click()
        expect(page.locator("#home")).to_be_visible()
        expect(page.locator("#usaPanel")).to_be_hidden()
        expect(page.locator("#usaToggle")).to_have_attribute("aria-expanded", "false")
        expect(page.locator("#usaArrow")).to_have_text("▾")
        page.screenshot(path=str(artifacts / "02-home-usa-collapsed-390x844.png"), full_page=False)
        with page.expect_response("**/api/v1/mls/overview"):
            page.locator("#usaToggle").click()
        expect(page.locator("#usaPanel")).to_be_visible()
        expect(page.locator("#usaToggle")).to_have_attribute("aria-expanded", "true")
        expect(page.locator("#usaArrow")).to_have_text("▴")
        expect(page.locator("#home .card")).to_have_count(2)
        expect(page.locator("#italyPanel")).to_be_hidden
        assert page.locator("#home > main > section.card").evaluate_all(
            "(cards) => cards.map(card => card.id).join(',')"
        ) == "usaCard,italyCard"
        expect(page.locator("#countryFooter")).not_to_contain_text("American Soccer Analysis")
        expect(page.locator("#countryFooter")).not_to_contain_text("CC BY-SA 4.0")
        expect(page.locator("#calibrationLine")).to_contain_text("nicio formulă mai bună")
        expect(page.locator("#lastUpdated")).to_contain_text("Actualizat la")
        expect(page.locator("#syncWarning")).to_be_hidden()
        expect(page.locator("#sourceCoverage")).to_have_count(0)
        expect(page.locator("#home")).not_to_contain_text("30 echipe")
        page.screenshot(path=str(artifacts / "03-home-expanded-390x844.png"), full_page=False)
        expect(page.locator("#usaPanel")).to_be_visible()
        assert page.locator("#usaPanel").evaluate("(panel) => panel.parentElement.id") == "usaCard"
        expect(page.locator("#standingsSections .row")).to_have_count(3)
        expect(page.locator("#openLambda .title")).to_have_text("MLS TOTAL")
        expect(page.locator("#openWest .title")).to_have_text("MLS VEST")
        expect(page.locator("#openEast .title")).to_have_text("MLS EST")
        expect(page.locator("#openLambda .sub")).to_contain_text("30 de echipe")
        expect(page.locator("#openWest .sub")).to_contain_text("15 echipe")
        expect(page.locator("#openEast .sub")).to_contain_text("15 echipe")
        assert page.locator("#standingsSections .row").evaluate_all(
            "(rows) => rows.map(row => row.dataset.group).join(',')"
        ) == "all,west,east"
        expect(page.locator("#usaPanel")).not_to_contain_text("Goluri / meci")
        expect(page.locator("#usaPanel")).not_to_contain_text("λ mediu · program 30 zile")
        expect(page.locator("#usaToggle .usa-country")).to_contain_text("SUA")
        expect(page.locator("#usaToggle")).to_contain_text("🇺🇸")
        expect(page.locator("#usaToggle .country-mls")).to_have_count(0)
        expect(page.locator("#usaToggle > img")).to_have_count(0)
        lambda_box = page.locator("#countryLambda").bounding_box()
        toggle_box = page.locator("#usaToggle").bounding_box()
        assert lambda_box is not None and toggle_box is not None
        assert abs((lambda_box["x"] + lambda_box["width"] / 2) -
                   (toggle_box["x"] + toggle_box["width"] / 2)) <= 1
        logo_url = "https://media.api-sports.io/football/leagues/253.png"
        for selector in ("#openLambda .mls-logo", "#openWest .mls-logo", "#openEast .mls-logo"):
            logo = page.locator(selector)
            expect(logo).to_have_count(1)
            expect(logo).to_be_visible()
            expect(logo).to_have_attribute("src", logo_url)
            assert logo.evaluate("(img) => img.tagName.toLowerCase() === 'img'")
            box = logo.bounding_box()
            assert box is not None and box["width"] == 36 and box["height"] == 36
            assert logo.evaluate("(img) => getComputedStyle(img).borderRadius") == "0px"
            assert logo.evaluate("(img) => getComputedStyle(img).clipPath") == "none"
        expect(page.locator("#countryLambda")).to_have_text("2,84")
        page.screenshot(path=str(artifacts / "04-usa-expanded-390x844.png"), full_page=False)
        page.locator("#usaToggle").click()
        expect(page.locator("#usaPanel")).to_be_hidden()
        expect(page.locator("#usaArrow")).to_have_text("▾")
        page.locator("#usaToggle").click()
        expect(page.locator("#usaPanel")).to_be_visible()

        page.locator("#openLambda").click()
        expect(page.locator("#conference")).to_be_visible()
        expect(page.locator("#conferenceTitle")).to_have_text("MLS TOTAL")
        expect(page.locator("#teams button.team")).to_have_count(30)
        expect(page.locator("#teams button.team").first.locator(".pos")).to_have_text("1")
        expect(page.locator("#teams button.team").first.locator(".name")).to_have_text("Lambda Team 1")
        expect(page.locator("#teams button.team").first.locator(".metric-value.total")).to_have_text("2,50")
        expect(page.locator("#teams button.team").first.locator(".pos")).to_have_text("1")
        page.locator('#conference [data-back="home"]').click()
        page.locator("#openWest").click()
        expect(page.locator("#conference")).to_be_visible()
        expect(page.locator("#conferenceTitle")).to_have_text("MLS VEST")
        expect(page.locator("#teams button.team")).to_have_count(15)
        expect(page.locator("#teams button.team .pos").first).to_have_text("1")
        expect(page.locator("#teams button.team .pill")).to_have_count(0)
        first_logo = page.locator("#teams button.team img").first
        expect(first_logo).to_have_attribute("src", "https://cdn.example/west-0.png")
        assert first_logo.bounding_box()["width"] == 28
        assert first_logo.bounding_box()["height"] == 28
        long_name = page.locator("#teams button.team .name").first
        assert long_name.evaluate("(node) => getComputedStyle(node).whiteSpace") == "nowrap"
        assert long_name.evaluate("(node) => getComputedStyle(node).textOverflow") == "ellipsis"
        assert long_name.evaluate("(node) => getComputedStyle(node).overflow") == "hidden"
        page.screenshot(path=str(artifacts / "05-west-standings-390x844.png"), full_page=False)
        page.locator("#teams button.team").first.click()
        expect(page.locator("#team")).to_be_visible()
        expect(page.locator("#teamName")).to_have_text("Team 100")
        team_logo = page.locator("#teamHeaderCrest img")
        expect(team_logo).to_have_attribute("src", "https://cdn.example/100.png")
        assert team_logo.bounding_box()["width"] == 36
        assert team_logo.bounding_box()["height"] == 36
        opponent_logo = page.locator("#team .team-match img").first
        assert opponent_logo.bounding_box()["width"] == 36
        assert opponent_logo.bounding_box()["height"] == 36
        expect(page.locator("#teamLambda")).to_have_text("Λ 1,38")
        expect(page.locator("#teamLastTitle")).to_have_text("ULTIMELE 5")
        expect(page.locator("#teamNextTitle")).to_have_text("URMĂTOARELE 3")
        assert page.locator("#teamOverviewPanel > section").evaluate_all(
            "(sections) => sections.map(section => section.id).join(',')"
        ) == "teamNextSection,teamLastSection"
        expect(page.locator("#teamLastMatches .team-match")).to_have_count(1)
        expect(page.locator("#teamNextMatches .team-match")).to_have_count(1)
        expect(page.locator("#teamLastMatches .team-match-side.selected")).to_have_count(1)
        expect(page.locator("#teamNextMatches .team-match-side.selected")).to_have_count(1)
        expect(page.locator("#teamLastMatches .team-match-grid").first.locator(".team-match-side").first).to_contain_text("Past FC")
        expect(page.locator("#teamLastMatches .team-match-grid").first.locator(".team-match-side").last).to_contain_text("Team 100")
        expect(page.locator("#teamLastMatches .team-match-grid").first.locator(".team-match-side").last).to_have_class(re.compile("selected"))
        expect(page.locator("#teamNextMatches .team-match-grid").first.locator(".team-match-side").first).to_contain_text("Team 100")
        expect(page.locator("#teamNextMatches .team-match-grid").first.locator(".team-match-side").first).to_have_class(re.compile("selected"))
        expect(page.get_by_text("08.12.2026 20:30")).to_be_visible()
        expect(page.get_by_text("Opponent FC")).to_be_visible()
        expect(page.get_by_text("07.12.2026")).to_be_visible()
        expect(page.get_by_text("1 : 2")).to_be_visible()
        expect(page.get_by_text("retroactiv")).to_have_count(0)
        expect(page.get_by_text("calculat din istoricul MLS")).to_have_count(0)
        expect(page.locator("#teamNextMatches .team-match")).not_to_contain_text("calculat")
        expect(page.locator("#teamLastMatches .team-match-total")).to_have_text("—")
        page.screenshot(path=str(artifacts / "07-team-390x844.png"), full_page=False)
        page.locator("#teamLastMatches .team-match").click()
        expect(page.locator("#match")).to_be_visible()
        expect(page.locator(".match-score")).to_have_text("2 : 1")
        expect(page.locator(".match-status").nth(0)).to_have_text("TERMINAT")
        expect(page.locator(".match-status").nth(1)).to_have_text("07.12.2026")
        expect(page.locator("#matchContent")).to_contain_text("Λ GAZDE")
        expect(page.locator("#matchContent")).to_contain_text("Λ TOTAL")
        expect(page.locator("#matchContent")).to_contain_text("Λ OASPEȚI")
        expect(page.locator("#matchContent")).not_to_contain_text("retroactiv")
        expect(page.locator("#matchContent")).to_contain_text("Home Scorer")
        expect(page.locator("#matchContent")).to_contain_text("pasă: Home Assist")
        expect(page.locator("#matchContent")).to_contain_text("Penalty")
        expect(page.locator("#matchContent")).to_contain_text("Autogol")
        expect(page.locator("#matchContent")).to_contain_text("intră Incoming Player")
        expect(page.locator("#matchContent")).to_contain_text("iese Outgoing Player")
        expect(page.locator("#matchContent")).to_contain_text("DEPARTAJARE")
        expect(page.locator("#matchContent")).not_to_contain_text("xG Aloha")
        expect(page.locator("#matchContent")).not_to_contain_text("xG ASA")
        expect(page.locator("#matchContent")).not_to_contain_text("American Soccer Analysis")
        expect(page.locator("#matchContent")).not_to_contain_text("Formula Lambda")
        page.screenshot(path=str(artifacts / "08-match-played-390x844.png"), full_page=False)
        page.locator("#matchBack").click()
        page.locator("#teamNextMatches .team-match").click()
        expect(page.locator("#match")).to_be_visible()
        expect(page.locator(".match-score")).to_have_text("20:30")
        expect(page.locator("#matchContent")).to_contain_text("08.12.2026")
        expect(page.locator("#matchContent")).not_to_contain_text("DESFĂȘURARE")
        page.screenshot(path=str(artifacts / "09-match-scheduled-390x844.png"), full_page=False)
        page.locator("#matchBack").click()
        page.locator("#teamBack").click()
        expect(page.locator("#conference")).to_be_visible()
        page.locator('[data-back="home"]').click()
        expect(page.locator("#home")).to_be_visible()
        page.locator("#openEast").click()
        expect(page.locator("#conferenceTitle")).to_have_text("MLS EST")
        expect(page.locator("#teams button.team")).to_have_count(15)
        expect(page.locator("#teams button.team .pos").first).to_have_text("1")
        expect(page.locator("#teams button.team .pill")).to_have_count(0)
        page.screenshot(path=str(artifacts / "06-east-standings-390x844.png"), full_page=False)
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
            return {"data": {"lambda_total": "—", "sections": [
                {"id": "west", "name": "MLS Vest", "group_name": "Western Conference", "available": True},
                {"id": "east", "name": "MLS Est", "group_name": "Eastern Conference", "available": True},
            ]}, "database": "connected_read_only"}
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
        page = browser.new_page(viewport={"width": 390, "height": 844})
        page.route("http://lambda.test/api/v1/**", lambda route: route.fulfill(
            status=200, content_type="application/json",
            body=json.dumps(payload(route.request.url.split("lambda.test", 1)[-1])),
        ))
        page.set_content(html, wait_until="domcontentloaded")
        page.locator("#enterLambda").click()
        page.locator("#usaToggle").click()
        page.locator("#openWest").click()
        page.locator("#teams button.team").click()
        expect(page.get_by_text("Programul nu este disponibil încă")).to_be_visible()
        browser.close()



def test_mls_home_exposes_only_lambda_and_official_conference_views():
    html = TestClient(app).get("/").text.replace(
        "<head>", '<head><base href="http://lambda.test/">', 1
    )

    def payload(path):
        if path == "/api/v1/mls/overview":
            return {"data": {"sections": [
                {"id": "overall", "name": "Clasament general"},
                {"id": "northeast", "name": "Northeast Division"},
            ]}, "database": "connected_read_only"}
        return {"data": [], "database": "connected_read_only"}

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        page = browser.new_page(viewport={"width": 390, "height": 844})
        page.route("http://lambda.test/api/v1/**", lambda route: route.fulfill(
            status=200, content_type="application/json",
            body=json.dumps(payload(route.request.url.split("lambda.test", 1)[-1])),
        ))
        page.set_content(html, wait_until="domcontentloaded")
        page.locator("#enterLambda").click()
        page.locator("#usaToggle").click()
        expect(page.locator("#openLambda")).to_be_visible()
        expect(page.locator("#openEast")).to_be_visible()
        expect(page.locator("#openWest")).to_be_visible()
        expect(page.locator("#standingsSections button")).to_have_count(3)
        expect(page.locator("#standingsSections")).not_to_contain_text("Northeast")
        browser.close()



def test_sync_warning_is_visible_after_36_hours():
    html = TestClient(app).get("/").text.replace(
        "<head>", '<head><base href="http://lambda.test/">', 1
    )

    def payload(path):
        if path == "/api/v1/mls/overview":
            return {"data": {
                "lambda_total": "3,01",
                "last_sync_success_at": "2026-12-06T00:00:00+00:00",
                "last_calibration_at": "2026-12-01T08:00:00+00:00",
                "last_calibration_status": "success",
                "calibration_has_candidate": True,
                "sections": [],
            }}
        return {"data": []}

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        page = browser.new_page(viewport={"width": 390, "height": 844})
        page.route("http://lambda.test/api/v1/**", lambda route: route.fulfill(
            status=200, content_type="application/json",
            body=json.dumps(payload(route.request.url.split("lambda.test", 1)[-1])),
        ))
        page.set_content(html, wait_until="domcontentloaded")
        page.locator("#enterLambda").click()
        with page.expect_response("**/api/v1/mls/overview"):
            page.locator("#usaToggle").click()
        expect(page.locator("#syncWarning")).to_be_visible()
        expect(page.locator("#calibrationLine")).to_contain_text("există candidat")
        browser.close()

def test_italy_country_card_expands_to_independent_serie_a_and_serie_b_screens():
    html = TestClient(app).get("/").text.replace(
        "<head>", '<head><base href="http://lambda.test/">', 1
    )
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        page = browser.new_page(viewport={"width": 390, "height": 844})
        page.set_content(html, wait_until="domcontentloaded")
        page.locator("#enterLambda").click()
        expect(page.locator("#home")).to_be_visible()
        expect(page.locator("#usaCard")).to_be_visible()
        expect(page.locator("#italyCard")).to_be_visible()
        assert page.locator("#home > main > section.card").evaluate_all(
            "(cards) => cards.map(card => card.id).join(',')"
        ) == "usaCard,italyCard"
        expect(page.locator("#italyPanel")).to_be_hidden()
        page.locator("#italyToggle").click()
        expect(page.locator("#italyPanel")).to_be_visible()
        expect(page.locator("#italyToggle")).to_have_attribute("aria-expanded", "true")
        expect(page.locator("#italyPanel .italy-competition")).to_have_count(2)
        expect(page.locator("#openSerieA .title")).to_have_text("SERIE A")
        expect(page.locator("#openSerieB .title")).to_have_text("SERIE B")
        page.locator("#openSerieA").click()
        expect(page.locator("#competition")).to_be_visible()
        expect(page.locator("#competitionTitle")).to_have_text("SERIE A")
        expect(page.locator("#competitionSubtitle")).to_contain_text("PRIMA LIGĂ")
        expect(page.locator("#competitionPlaceholder")).to_contain_text("motorului propriu")
        page.locator('#competition [data-back="home"]').click()
        page.locator("#openSerieB").click()
        expect(page.locator("#competition")).to_be_visible()
        expect(page.locator("#competitionTitle")).to_have_text("SERIE B")
        expect(page.locator("#competitionSubtitle")).to_contain_text("A DOUA LIGĂ")
        browser.close()
