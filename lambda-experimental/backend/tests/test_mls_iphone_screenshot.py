from pathlib import Path

from playwright.sync_api import sync_playwright


def test_capture_lambda_splash_at_iphone_width():
    html = Path(__file__).resolve().parents[2] / "frontend" / "index.html"
    screenshot = Path.cwd() / "artifacts" / "lambda-iphone-390x844.png"
    screenshot.parent.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        page = browser.new_page(viewport={"width": 390, "height": 844}, device_scale_factor=2)
        page.goto(html.resolve().as_uri())
        page.screenshot(path=str(screenshot), full_page=True)
        assert page.locator("#splash").is_visible()
        assert screenshot.exists() and screenshot.stat().st_size > 0
        browser.close()
