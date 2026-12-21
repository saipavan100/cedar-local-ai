"""Browser-only regression test, using local fixtures and no actual chat data."""
from pathlib import Path
import pytest
from agents.desktop_automation import resolve_executable


def test_crew_ui():
    playwright = pytest.importorskip("playwright.sync_api")
    try:
        chrome = resolve_executable("chrome")
    except FileNotFoundError:
        pytest.skip("Chrome unavailable")
    dashboard = Path(__file__).resolve().parents[1]/"dashboard"
    with playwright.sync_playwright() as driver:
        browser = driver.chromium.launch(executable_path=chrome,headless=True)
        page = browser.new_page(viewport={"width":1300,"height":820})
        selected = ["qwen3:4b-instruct-2507-q4_K_M"]
        errors = []
        pending = []
        page.on("pageerror",lambda e: errors.append(str(e)))
        def route(r):
            path = r.request.url.split("cedar.test")[-1].split("?")[0]
            if path == "/approvals":
                return r.fulfill(json={"items":pending})
            if path == "/approvals/first/approve":
                pending[:] = [{"kind":"terminal","action_id":"second","id":"second","label":"Get-NetAdapter"}]
                return r.fulfill(json={"status":"failed","output":"old PowerShell error",
                    "message":"Review the next command.","next_action":pending[0]})
            if path == "/approvals/second/approve":
                pending.clear()
                return r.fulfill(json={"status":"done","message":"Wi-Fi is up.","output":"Wi-Fi Up"})
            if path.startswith("/static/portraits/"):
                return r.fulfill(status=404,body="")
            if path=="/" or path.startswith("/static/"):
                return r.fulfill(path=str(dashboard/(path.split("/")[-1] or "index.html")))
            if path=="/settings/voice/dictate":
                assert r.request.headers["x-cedar-voice"]=="1"
                return r.fulfill(json={"text":"check my calendar"})
            if path=="/settings/models":
                if r.request.method=="POST":
                    selected.append(r.request.post_data_json["model"])
                return r.fulfill(json={"models":[selected[0],"qwen3:4b-instruct-q8_0"],"selected":selected[-1],"tools":True})
            data={"/auth/status":{"authenticated":True},"/settings/mode":{"mode":"manual"},
                  "/settings/skills":{"skills":[],"tools":[]},"/approvals":{"items":[]}}
            r.fulfill(json=data.get(path,[]))
        page.route("**/*",route)
        page.goto("http://cedar.test/")
        page.set_default_timeout(5000)
        page.emulate_media(reduced_motion="no-preference")
        page.click("#model")
        assert page.locator("#modelName").inner_text()=="Qwen 3"
        assert page.locator("#modelSize").inner_text()=="4B"
        page.keyboard.press("ArrowDown")
        page.keyboard.press("Enter")
        page.wait_for_selector('#model[title="qwen3:4b-instruct-q8_0"]')
        assert selected[-1]=="qwen3:4b-instruct-q8_0"
        page.evaluate("if(!crypto.randomUUID) crypto.randomUUID=()=> '536b91a0-0deb-47b9-b5cc-ec985dd48a19'")
        page.fill("#prompt","Draft")
        page.get_by_role("button",name="Dictate",exact=True).click()
        page.wait_for_function("document.querySelector('#prompt').value === 'Draft check my calendar'")
        assert page.locator(".cedar-voice [role=status]").inner_text()=="Review your draft before sending."
        page.fill("#prompt","keep my draft")
        page.click("#crewSwap")
        for name in ["luffy","naruto","gojo","goku","zoro"]:
            page.click("#pick-"+name)
            assert page.locator(".skillFx").count()==1
            assert page.locator("#crewArt").evaluate("img=>img.complete && img.naturalWidth>0 && img.dataset.panel===document.documentElement.dataset.crew")
            page.wait_for_timeout(230)
            assert page.evaluate("document.querySelector('canvas').getContext('2d').getImageData(0,0,400,230).data.some(x=>x)")
        page.set_input_files("#portraitUpload",str(dashboard/"voyage.png"))
        page.wait_for_selector("#crewArt",state="attached")
        page.wait_for_timeout(350)
        page.click("#crewClose")
        pending.append({"kind":"terminal","action_id":"first","id":"first","label":"first command",
                        "status":"awaiting_approval"})
        page.evaluate("""r => {
            const bubble = document.createElement('div');
            bubble.className='message';
            bubble.innerHTML='<div class="message-content"></div>';
            document.querySelector('#messages').append(bubble);
            window.cedarRenderSteps(bubble,[{tool:'terminal',result:r}]);
        }""", pending[0])
        page.locator('#messages .approve').click()
        page.locator('#messages [data-approval-id="second"] .approve').click()
        page.wait_for_selector('#messages details:has-text("Command details")')
        assert "Wi-Fi is up." in page.locator("#messages").inner_text()
        assert "old PowerShell error" not in page.locator("#messages").inner_text()
        page.locator('#messages summary:has-text("Previous attempt")').click()
        assert "old PowerShell error" in page.locator("#messages").inner_text()
        assert page.input_value("#prompt")=="keep my draft"
        page.click("#newChat")
        assert page.locator(".skillFx").count()==1
        assert page.locator("body").evaluate("e=>e.style.filter.includes('cedar-impact')")
        page.wait_for_timeout(1150)
        assert page.locator("body").evaluate("e=>!e.style.filter")
        page.reload()
        page.wait_for_selector("#crewArt",state="visible")
        assert page.locator("html").get_attribute("data-crew")=="zoro"
        page.emulate_media(reduced_motion="reduce")
        page.click("#newChat")
        assert not page.locator(".skillFx").count()
        page.emulate_media(reduced_motion="no-preference")
        page.click("#crewOpen")
        page.click("#crewReset")
        page.wait_for_timeout(250)
        page.click("#crewClose")
        assert not errors
        browser.close()
