"""Playwright 촬영: 스크린샷과 기능 오류 수집."""
import base64, pathlib
from playwright.sync_api import sync_playwright


def capture(target, out_path, viewport=(1280, 800), timeout_sec=30):
    """URL 또는 로컬 html 경로를 렌더링해 스크린샷을 저장한다.

    반환: {"screenshot": 경로, "errors": [콘솔/페이지/네트워크 오류]}
    """
    t = str(target)
    url = t if t.startswith(("http://", "https://")) else pathlib.Path(t).resolve().as_uri()
    errors = []
    with sync_playwright() as p:
        try:
            browser = p.chromium.launch()
        except Exception:
            browser = p.chromium.launch(channel="msedge")
        page = browser.new_page(viewport={"width": viewport[0], "height": viewport[1]})
        page.on("console", lambda m: errors.append(f"console: {m.text}") if m.type == "error" else None)
        page.on("pageerror", lambda e: errors.append(f"page: {e}"))
        page.on("requestfailed", lambda r: errors.append(f"request: {r.url}"))
        try:
            page.goto(url, wait_until="networkidle", timeout=timeout_sec * 1000)
        except Exception as e:
            errors.append(f"load: {e}")
        page.wait_for_timeout(400)
        interactions = []
        try:
            buttons = page.locator("button:visible")
            n = min(buttons.count(), 10)
            for i in range(n):
                before = len(page.evaluate("document.body.innerHTML"))
                try:
                    buttons.nth(i).click(timeout=1500)
                except Exception as e:
                    interactions.append(f"버튼 {i + 1}: 클릭 실패({type(e).__name__})")
                    continue
                page.wait_for_timeout(250)
                after = len(page.evaluate("document.body.innerHTML"))
                interactions.append(f"버튼 {i + 1}: {'화면 변화 있음' if after != before else '화면 변화 없음'}")
            page.goto(url, wait_until="networkidle", timeout=timeout_sec * 1000)
            page.wait_for_timeout(250)
        except Exception as e:
            errors.append(f"interaction probe: {e}")
        page.screenshot(path=str(out_path), full_page=True)
        browser.close()
    return {"screenshot": str(out_path), "errors": errors, "interactions": interactions}

def data_uri(png_path):
    return "data:image/png;base64," + base64.b64encode(pathlib.Path(png_path).read_bytes()).decode()
