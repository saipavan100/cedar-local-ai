"""Explicit YouTube requests and verified playback."""
import re
from urllib.parse import parse_qs, urlsplit
from agents import jobs

HOSTS = {"youtube.com", "www.youtube.com", "m.youtube.com"}
ORDER = ["first", "second", "third", "fourth", "fifth"]


def watch_url(url):
    u = urlsplit(url)
    if u.scheme != "https":
        return None
    if u.netloc == "youtu.be":
        key = u.path[1:]
    elif u.netloc in HOSTS and u.path == "/watch":
        key = parse_qs(u.query).get("v", [""])[0]
    else:
        return None
    if re.fullmatch(r"[\w-]{11}", key, re.ASCII):
        return "https://www.youtube.com/watch?v=" + key


def player_request(url):
    u = urlsplit(url)
    return (u.scheme == "https" and u.netloc in HOSTS and
            u.path in {"/youtubei/v1/player", "/youtubei/v1/next", "/youtubei/v1/search"})


def normalize(text):
    text = re.sub(r"^\s*(?:(?:(?:can|could|would) (?:you|u)|please|try(?: to)?)\s+)+", "", text, flags=re.I)
    return re.sub(r"^(?:opening|launching|launch|starting|start)\s+(?=(?:google )?(?:chrome|brave|edge|youtube)\b)", "open ", text, flags=re.I)


def intent(text):
    cmd = re.sub(r'"[^"]*"', lambda m: " " * len(m[0]), text)
    action = re.search(r"(?:^|(?:\b(?:and|then|to)|,)\s+)(?:please )?(?:play|watch|listen to)\s+", cmd, re.I)
    if not action:
        return
    if re.search(r"\b(?:youtube|video|brave|chrome|edge|youtu\.be|result|link)\b", cmd, re.I):
        return action


def playback(text, action, browser, address):
    if address:
        url = watch_url(address.rstrip(".,)"))
        if not url:
            raise ValueError("Playback needs a YouTube watch link or a video title.")
        return {"op":"play", "url":url, "browser":browser}
    target = text[action.end():].strip(" .,?!")
    target = re.sub(r"^any (?:of (?:the )?)?(?:videos? (?:of|about) )?", "", target, flags=re.I)
    target = re.sub(r"(?:\s+(?:on|in|using)\s+(?:youtube|brave|chrome|edge))+$", "", target, flags=re.I)
    if not re.search(r"\bvideo (on|about) ", target, re.I):
        target = re.sub(r"^(?:the |a )?(?:youtube )?video (?:of|by) (.+?) (?:on|about) ", r"\1 video on ", target, flags=re.I)
    target = re.sub(r"^(?:on youtube\s+)?(?:the |a )?(?:youtube )?(?:video (?:of |by |on |about )?)?", "", target, flags=re.I)
    ordinal = re.fullmatch(r"(first|second|third|fourth|fifth|\d+)(?:st|nd|rd|th)?(?: result| link| video| one)?", target, re.I)
    index = None
    if ordinal:
        word = ordinal[1].lower()
        index = int(word) if word.isdigit() else ORDER.index(word)+1
        if not 1 <= index <= 10:
            raise ValueError("Choose a result from 1 to 10.")
    search = re.search(r"\b(?:search|find|look up)\s+(?:(?:on )?youtube\s+)?(?:for )?(.+?)\s*(?:and)?$", text[:action.start()].strip(), re.I)
    if search and (index or target.lower() in ("it","that","the video")):
        target = search[1]
    elif index:
        return {"op":"play_result","index":index,"browser":browser}
    target = target.strip(' "')
    creator = ""
    match = re.fullmatch(r"(.+?)(?:'s)?\s+video\s+(?:on|about)\s+(.+)", target, re.I)
    by = re.fullmatch(r"(.+?)\s+by\s+(.+)", target, re.I)
    if match:
        creator, target = match.groups()
    elif by:
        target, creator = by.groups()
    if not target or target.lower() in ("it","video","that"):
        raise ValueError("Give a YouTube title, watch link or numbered result.")
    return dict(op="play", browser=browser, query=(creator+" "+target).strip(),
                creator=creator, topic=target, index=index)


def choose(rows, task):
    live = bool(re.search(r"\blive\b",task.get("topic",""),re.I))
    if live:
        rows = [r for r in rows if r.get("live")]
    if task["index"] and not live:
        return next(iter(rows[task["index"]-1:]), None)
    def channel(s):
        return re.sub(r"\W", "", s.casefold())
    def words(s):
        return set(re.findall(r"\w+", s.casefold())) - set("the a an why is of on in to".split())
    wanted = words(task["topic"])
    if live:
        wanted -= {"live","stream","video","any"}
    matches = [r for r in rows if wanted and wanted <= words(r["title"])
               and (not task["creator"] or channel(r["channel"]) == channel(task["creator"]))]
    if live and (not task["creator"] or task["index"]):
        return next(iter(matches[(task["index"] or 1)-1:]),None)
    return matches[0] if len(matches)==1 else None


def play(agent, task):
    from agents.tools import SEARCH_SITES
    from urllib.parse import quote_plus
    page = agent.page
    url = task.get("url")
    if task["op"] == "play_result":
        links = agent.links[task["index"]-1:]
        url = links and watch_url(links[0]["url"])
        if not url:
            raise ValueError("That result is unavailable or isn't a YouTube video.")
    if not url:
        live = bool(re.search(r"\blive\b",task["topic"],re.I))
        agent._navigate(SEARCH_SITES["youtube"] + quote_plus(task["query"]) + ("&sp=EgJAAQ%253D%253D" if live else ""))
        selector = "ytd-video-renderer:visible a#video-title:visible"
        page.locator(selector).first.wait_for(timeout=10000)
        rows = page.locator(selector).evaluate_all("""nodes => nodes.slice(0,10).map(a => ({
          url:a.href, title:a.innerText.trim().slice(0,140),
          live:!!a.closest('ytd-video-renderer').querySelector('[overlay-style="LIVE"],.badge-style-type-live-now,[aria-label="LIVE"],[aria-label="Live now"]'),
          channel:a.closest('ytd-video-renderer').querySelector('#channel-name a')?.innerText.trim() || ''
        }))""")
        agent.links = [dict(r,url=watch_url(r["url"])) for r in rows if watch_url(r["url"])]
        selected = choose(agent.links, task)
        if not selected:
            choices = [f"{i}. {r['title']} ({r['channel']})" for i,r in enumerate(agent.links,1)]
            return {"message":"No unique match. Nothing played. Choose a numbered video, for example Play the second result.\n" + "\n".join(choices), "exit_code":1}
        url = selected["url"]
    jobs.check()
    agent._navigate(url)
    if task.get("topic") and re.search(r"\blive\b",task["topic"],re.I):
        page.locator("#movie_player.ytp-live, #movie_player .ytp-live-badge:visible").first.wait_for(timeout=8000)
    video = page.locator("#movie_player video.html5-main-video").first
    video.wait_for(state="visible", timeout=10000)
    if video.evaluate("v=>v.paused"):
        if watch_url(page.url) != url:
            raise ValueError("The requested video is no longer open.")
        if agent.mcp:
            agent.mcp.play_button()
        else:
            page.locator("#movie_player .ytp-play-button").first.click(timeout=3000)
    baseline = None
    for _ in range(40):
        jobs.check()
        page.wait_for_timeout(300)
        now = video.evaluate("""v => v.paused || v.ended || v.seeking || v.readyState < 2 ||
          v.closest('.ad-showing,.ad-interrupting') ? null : v.currentTime""")
        if watch_url(page.url) != url:
            break
        if now is not None and baseline is not None and now > baseline + .5:
            return {"message":"Playback verified. " + page.title() + "\n" + url}
        if now is None or baseline is None:
            baseline = now
    return {"message":"Playback unverified. Check the player for an ad, pause or consent prompt.", "exit_code":1}
