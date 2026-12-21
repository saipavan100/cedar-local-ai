import pytest
from agents import browser_tasks as web, media
from agents.browser_agent import BrowserAgent

PROMPT = "try opening brave and play the video of mrwhosetheboss video on why internet is dead"


@pytest.mark.parametrize("verb",["pause","resume"])
def test_video_followup(verb,monkeypatch):
    from unittest.mock import Mock
    from agents.browser_context import resolve
    text = resolve(verb+" it.",["Play the first live stream."])
    assert web.is_browser_turn(text)
    tasks, _ = web.plan(text,None)
    agent = BrowserAgent(headless=True)
    monkeypatch.setattr(agent,"_check_url",lambda url: url)
    agent.page = Mock(url="https://www.youtube.com/watch?v=abcdefghijk")
    agent.page.is_closed.return_value = False
    video = agent.page.locator.return_value.first
    video.evaluate.side_effect = [None, True]
    assert verb in agent.execute(tasks[0])["message"].lower()
    agent.page.url="https://example.com/"
    with pytest.raises(ValueError):
        agent.execute(tasks[0])


@pytest.mark.parametrize("text,engine", [
    (PROMPT, "brave"),
    ("could u please launch chrome then watch why internet is dead by mrwhosetheboss", "chrome"),
    ("start edge and go to youtube and play mrwhosetheboss video about why internet is dead", "edge"),
])
def test_route(text,engine):
    assert web.is_browser_turn(text)
    task, = web.plan(text,None)[0]
    assert task["op"]=="play" and task["browser"]==engine
    assert task["query"]=="mrwhosetheboss why internet is dead"
    assert "play" in web.run_browser("v",None,text,"plan")["answer"]


def test_no_unwanted_play():
    for text in ("how to play videos in brave", "play chess", "find a file named brave"):
        assert not web.is_browser_turn(text)
    assert web.plan('try opening brave and search youtube for "play music"',None)[0][0]["op"]=="search"
    with pytest.raises(ValueError):
        web.plan("open brave and do not play a video",None)
    assert not media.watch_url("https://youtube.com.evil.org/watch?v=abcdefghijk")
    assert not media.player_request("https://www.youtube.com/youtubei/v1/comment")
    assert media.player_request("https://www.youtube.com/youtubei/v1/player")


def test_results():
    task = web.plan("search youtube for jazz and play the second result",None)[0][0]
    assert task["index"]==2 and task["query"]=="jazz"
    assert web.plan("play the first result",None)[0][0]["op"]=="play_result"
    assert web.plan("play https://youtu.be/abcdefghijk",None)[0][0]["url"].endswith("watch?v=abcdefghijk")
    task = web.plan(PROMPT,None)[0][0]
    a = dict(title="Why the Internet Is Dead",channel="Mrwhosetheboss")
    b = dict(a,channel="other")
    assert media.choose([b,a],task)==a
    assert media.choose([b],task) is None
    assert media.choose([a,a],task) is None


def test_approval(monkeypatch):
    pending = []
    monkeypatch.setattr(web.approvals,"queue",lambda kind,label,fn: pending.append(fn) or {"message":label})
    monkeypatch.setattr(BrowserAgent,"execute",lambda self,t: {"exit_code":1,"message":"paused"} if t["op"]=="play" else {})
    try:
        assert "play" in web.run_browser("media",None,PROMPT,"manual")["answer"]
        assert pending[0]()["exit_code"]==1
    finally:
        web.close("media")


def test_player(monkeypatch):
    from agents.desktop_automation import resolve_executable
    try:
        resolve_executable("chrome")
    except FileNotFoundError:
        pytest.skip("Chrome unavailable")
    agent = BrowserAgent(headless=True)
    def fixture(route):
        html = """<ytd-video-renderer><div id="channel-name"><a>Mrwhosetheboss</a></div>
        <a id="video-title" href="/watch?v=abcdefghijk">Why the Internet is Dead</a></ytd-video-renderer>"""
        if "/watch?" in route.request.url:
            html = """<title>Test video</title><div id="movie_player">
            <video class="html5-main-video" muted></video>
            <button class="ytp-play-button" onclick="document.querySelector('video').play()">Play</button></div>
            <script>let c=document.createElement('canvas'),v=document.querySelector('video');
            v.srcObject=c.captureStream(20);setInterval(()=>c.getContext('2d').fillRect(0,0,5,5),50)</script>"""
        route.fulfill(content_type="text/html",body=html)
    monkeypatch.setattr(agent,"_guard",fixture)
    monkeypatch.setattr(agent,"_check_url",lambda u:u)
    try:
        task = web.plan(PROMPT,None)[0][0]
        task["browser"]="chrome"
        assert "Playback verified" in agent.execute(task)["message"]
    finally:
        agent.close()


def test_mcp_brave_live(monkeypatch):
    from agents import playwright_mcp
    from agents.desktop_automation import resolve_executable
    if not playwright_mcp.installed():
        pytest.skip("MCP not installed")
    try:
        resolve_executable("brave")
    except FileNotFoundError:
        pytest.skip("Brave not installed")
    agent = BrowserAgent(headless=True)
    calls = []
    original = playwright_mcp.Bridge.call
    def trace(self,method,params):
        if method=="tools/call":
            calls.append(params["name"])
        return original(self,method,params)
    monkeypatch.setattr(playwright_mcp.Bridge,"call",trace)
    def fixture(route):
        html = """<ytd-video-renderer><a id="video-title" href="/watch?v=12345678901">BGMI LIVE replay</a></ytd-video-renderer>
        <ytd-video-renderer><span overlay-style="LIVE">LIVE</span>
        <a id="video-title" href="/watch?v=abcdefghijk">BGMI India</a></ytd-video-renderer>"""
        if "/watch?" in route.request.url:
            html = """<title>BGMI Stream</title><div id="movie_player" class="ytp-live">
            <video class="html5-main-video" muted></video>
            <button class="ytp-play-button" onclick="document.querySelector('video').play()">Play</button></div>
            <script>let c=document.createElement('canvas'),v=document.querySelector('video');
            v.srcObject=c.captureStream(20);setInterval(()=>c.getContext('2d').fillRect(0,0,5,5),50)</script>"""
        route.fulfill(content_type="text/html",body=html)
    monkeypatch.setattr(agent,"_guard",fixture)
    monkeypatch.setattr(agent,"_check_url",lambda u:u)
    try:
        task=web.plan("can u open bgmi live in brave",None)[0][0]
        result=agent.execute(task)
        assert "Playback verified" in result["message"] and "abcdefghijk" in result["message"]
        assert agent.engine=="brave"
        assert calls==["browser_navigate","browser_navigate","browser_click"]
    finally:
        agent.close()


def test_easychair():
    from agents.browser_context import select_paper
    tasks,_=web.plan("search a ICCNT 2025 paper pulished in epic series search for automated car parking space detection using yolo v11 by alex jordan smith search for this paper in easychair website and open it in brave",None)
    assert "google" not in tasks[0]["url"] and "ICCNT" not in tasks[0]["query"]
    assert tasks[1]["op"]=="paper"
    link=dict(title="Automated Car Parking Space Detection System Using YOLOV11",url="https://easychair.org/publications/paper/tW4N")
    assert select_paper([link],tasks[1]["topic"])==link["url"]
    assert not select_paper([dict(link,url="https://evil.example/publications/paper/tW4N")],tasks[1]["topic"])


def test_native_tool_selection():
    class Model:
        def chat(self,messages,tools):
            assert tools[0]["function"]["name"]=="browser_action"
            return {"tool_calls":[{"function":{"name":"browser_action","arguments":{"op":"scroll","value":"down"}}}]}
    assert web.plan("move down a little",Model())[0]==[dict(op="scroll",direction="down")]


def test_dual_paper_request(monkeypatch):
    from agents.desktop_automation import resolve_executable
    from agents.browser_context import select_paper
    text = ("search for automated car parking slot detection using yolo v11 in easychair website "
            "2025 paper and published in epic series and one of the author is alexjordan smith , "
            "can u open it in brave and chrome at a time")
    tasks,_=web.plan(text,None)
    assert tasks[1]["browsers"]==["brave","chrome"]
    assert "search for" not in tasks[0]["query"]
    assert tasks[1]["author"]=="alexjordan smith"
    title="Automated Car Parking Space Detection System Using YOLOV11"
    url="https://easychair.org/publications/paper/tW4N"
    assert select_paper([dict(title=title,url=url+"/open")],tasks[1]["topic"])==url
    assert select_paper([dict(title=title,url=url+"/open"),dict(title=title,url=url+"2")],tasks[1]["topic"]) is None
    assert web.plan("open https://example.org in chrome and brave",None)[0][0]["browsers"]==["chrome","brave"]
    try:
        for engine in ("brave","chrome"):
            resolve_executable(engine)
    except FileNotFoundError:
        pytest.skip("Both browsers needed")
    agent=BrowserAgent(headless=True)
    def fixture(self,route):
        html=f'<title>{title}</title><h1>{title}</h1><p>Alexjordan Smith Dale</p>'
        if "duckduckgo.com" in route.request.url:
            html=f'All Regions Argentina Australia <a class="result__a" href="{url}/open">{title}</a>'
        route.fulfill(content_type="text/html",body=html)
    monkeypatch.setattr(BrowserAgent,"_guard",fixture)
    monkeypatch.setattr(BrowserAgent,"_check_url",lambda self,u:u)
    try:
        records=[agent.execute(task) for task in tasks]
        answer=web.report(None,records,False,text)
        assert "All Regions" not in answer and "Argentina" not in answer
        assert "Brave opened" in answer and "Chrome opened" in answer
        assert agent.page.url==agent.companions["chrome"].page.url==url
        assert not agent.page.is_closed() and not agent.companions["chrome"].page.is_closed()
    finally:
        agent.close()
