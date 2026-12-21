from unittest.mock import Mock

import pytest
from agents import browser_tasks as web
from agents.browser_agent import BrowserAgent


def test_planning():
    tasks, summary = web.plan('Search Google for "Python basics" in Brave and open the second result and summarize it', None)
    assert tasks[0]["browser"] == "brave"
    assert tasks[0]["url"].endswith("Python+basics")
    assert tasks[1] == {"op":"follow","index":2}
    assert summary
    assert web.is_browser_turn("open the second result")
    assert not web.is_browser_turn("find a file named sai")
    assert web.plan('Fill "City" with "Hyderabad"',None)[0][0]["value"] == "Hyderabad"
    assert web.plan("scroll up",None)[0][0]["direction"] == "up"
    assert web.plan("go back",None)[0][0]["op"] == "back"
    with pytest.raises(ValueError):
        web.plan("click something", None)


def test_no_execution_in_plan(monkeypatch):
    monkeypatch.setattr(web,"_session",Mock(side_effect=AssertionError))
    assert not web.run_browser("x",None,"open https://1.1.1.1/","plan")["steps"]
    web._session.assert_not_called()


def test_manual_and_auto(monkeypatch):
    calls = []
    def queue(kind,label,callback):
        calls.append(callback)
        return {"message":"waiting","kind":kind}
    monkeypatch.setattr(web.approvals,"queue",queue)
    monkeypatch.setattr(BrowserAgent,"execute",lambda self,task: {"message":"ok"})
    try:
        web._session("x")
        web.run_browser("x",None,'Click "Next"',"auto")
        web.run_browser("x",None,'Fill "Name" with "Cedar"',"auto")
        web.run_browser("x",None,"scroll down","manual")
        assert len(calls) == 3
        assert calls[0]()["message"] == "ok"
        with pytest.raises(ValueError, match="changed or expired"):
            calls[1]()
    finally:
        web.close("x")


def test_browser_fixture(tmp_path,monkeypatch):
    """Real browser, synthetic site. Nothing is sent over the network."""
    from agents.desktop_automation import resolve_executable
    try:
        resolve_executable("chrome")
    except FileNotFoundError:
        pytest.skip("Chrome not installed")
    page = BrowserAgent(headless=True)
    page.workspace = tmp_path
    def fixture(route):
        if route.request.url.endswith("/guide"):
            return route.fulfill(content_type="text/html",body="""<title>Guide</title>
                <label>City<input type="text"></label><button onclick="document.title='Expanded'">More</button>
                <form><button>Continue</button></form><a href="/login">Account</a>""")
        route.fulfill(content_type="text/html",body='<title>Search</title><a href="/guide"><h3>Guide</h3></a>')
    monkeypatch.setattr(page,"_guard",fixture)
    try:
        result=page.execute({"op":"open","url":"https://1.1.1.1/"})
        assert result["links"][0]["title"]=="Guide"
        assert page.execute({"op":"follow","index":1})["title"]=="Guide"
        page.execute({"op":"fill","label":"City","value":"Hyderabad"})
        assert page.page.get_by_label("City").input_value()=="Hyderabad"
        assert page.execute({"op":"click","label":"More"})["title"]=="Expanded"
        with pytest.raises(PermissionError):
            page.execute({"op":"click","label":"Continue"})
        with pytest.raises(PermissionError):
            page.execute({"op":"click","label":"Account"})
        with pytest.raises(ValueError):
            page.execute({"op":"click","label":"More","expected_url":"https://1.1.1.1/"})
        page.execute({"op":"screenshot"})
        assert next(tmp_path.glob("*.png")).stat().st_size>0
        assert page.execute({"op":"back"})["title"]=="Search"
    finally:
        page.close()


def test_plain_english():
    assert web.is_browser_turn("can u open brave and search for trains")
    tasks,_=web.plan('Look up "click here and scroll" in Brave',None)
    assert len(tasks)==1 and tasks[0]["query"]=="click here and scroll"
    assert web.plan("Click the Help button",None)[0][0]["label"]=="Help"
    assert web.plan("Visit python.org",None)[0][0]["url"]=="https://python.org"
    assert web.plan("Search for salt and pepper on Google",None)[0][0]["query"]=="salt and pepper"
    assert "first" in web.run_browser("missing",None,"Read this page","auto")["answer"]


def test_observe_and_retry_visible_results(monkeypatch):
    calls=[]
    links=[{"title":"Cedar guide","url":"https://example.org/"+n} for n in ("a","b")]
    def execute(self,task):
        calls.append(task["op"])
        url=task.get("url") or task["expected_url"]
        title={"search":"Search","read":"Search","open":"404" if url.endswith("/a") else "Cedar guide"}[task["op"]]
        return {"url":url,"title":title,"links":links if task["op"]=="read" else [],"text":"article"}
    monkeypatch.setattr(BrowserAgent,"execute",execute)
    model=Mock()
    model.chat.return_value={"content":'{"url":"https://untrusted.invalid/"}'}
    try:
        result=web.run_browser("loop",model,"search for Cedar guide and open it","auto")
        assert calls==["search","read","open","open"]
        assert result["answer"]=="Opened Cedar guide\nhttps://example.org/b"
    finally:
        web.close("loop")


def test_search_alone_never_follows(monkeypatch):
    assert web.is_browser_turn("search for Cedar guide")
    assert not web.is_browser_turn("search for atlas file in my laptop")
    action=Mock(return_value={"title":"Search","url":"https://example.org/","links":[
        {"title":"Cedar guide","url":"https://example.org/a"}]})
    monkeypatch.setattr(BrowserAgent,"execute",action)
    try:
        assert "Cedar guide" in web.run_browser("plain",None,"search for Cedar guide","auto")["answer"]
        assert action.call_count==1
    finally:
        web.close("plain")
