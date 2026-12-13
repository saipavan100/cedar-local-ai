import pytest

from agents.browser_agent import BrowserAgent

agent = BrowserAgent()

# IP literals keep these tests offline (no DNS lookup).
BLOCKED = [
    "file:///C:/Windows/win.ini",
    "javascript:alert(1)",
    "http://localhost/",
    "http://127.0.0.1/",
    "http://192.168.1.1/",
    "https://user:pass@1.1.1.1/",
    "https://1.1.1.1:8080/",
    "https://1.1.1.1/login",
    "https://1.1.1.1/checkout?item=1",
    "x" * 3000,
]


@pytest.mark.parametrize("url", BLOCKED)
def test_blocked_urls(url):
    with pytest.raises(PermissionError):
        agent._check_url(url)


def test_public_https_allowed():
    assert agent._check_url(" https://1.1.1.1/search?q=lofi ") == "https://1.1.1.1/search?q=lofi"
