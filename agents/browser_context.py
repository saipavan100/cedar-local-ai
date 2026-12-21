"""Resolve terse follow-ups from user turns only, never from page content."""
import re
from urllib.parse import quote_plus
from agents import media


def resolve(text, history=()):
    t = " ".join(media.normalize(text).split()).strip(" .?!")
    if re.fullmatch(r"(pause|resume) it",t,re.I):
        for old in history[:3]:
            if re.fullmatch(r"(pause|resume) it[.!? ]*",old,re.I):
                continue
            if re.search(r"\b(youtube|yt|video|live stream)\b",old,re.I):
                return t.split()[0].lower()+" video"
            break
    if re.search(r"\b(?:never|don't|do not|don\u2019t|instead of)\b", t, re.I):
        return text.replace("\u2019","'")
    t = re.sub(r"^use playwright(?: mcp)? to ", "", t, flags=re.I)
    t = re.sub(r"\byt\b","youtube",t,flags=re.I) if "://" not in t and '"' not in t else t
    t = re.sub(r"^you opened (?:youtube|yt)[, ]+search (?:for )?", "search youtube for ", t, flags=re.I)
    correction = re.fullmatch(r"(?:(?:i asked (?:u|you) to )?open (?:it )?(?:in|on) (?:youtube|yt)|play (?:any(?: (?:one|of (?:it|them)))?|it|that|yt|youtube|one))",t,re.I)
    if correction:
        for old in history[:6]:
            if old == text:
                continue
            if re.match(r"^(?:use playwright|i asked|play (?:any|it|yt|that|one))",old,re.I):
                continue
            candidate = resolve(old)
            if re.match(r"^(?:play|watch|search youtube for) ",candidate,re.I) and not re.fullmatch(r"play (?:yt|youtube|it|any.*|that|one)",candidate,re.I):
                if re.match("search youtube for ",candidate,re.I) and not re.search(r"\band play\b",candidate,re.I):
                    return candidate+" and play the first result"
                return candidate
            if re.search(r"\b(?:docker|terminal|minikube|file|paper)\b",old,re.I):
                break
        return "play the first result"
    live = re.fullmatch(r"(?:open|play|watch|show me) (.+?\blive(?: stream| video)?)((?: (?:in|on|using) (?:brave|edge|chrome|youtube|yt))*)",t,re.I)
    if live and not re.search(r"\b(?:and|then) (?:play|watch|search|open)\b",t,re.I):
        return "play "+live[1]+live[2]+("" if "youtube" in live[2].lower() else " on youtube")
    if re.match(r"search youtube for ",t,re.I) and re.search(r" and open(?: it)?$",t,re.I):
        return re.sub(r" and open(?: it)?$", " and play the first result", t, flags=re.I)
    if re.match(r"(?:play|watch) ",t,re.I) and re.search(r"\blive\b",t,re.I) and not re.search(r"\b(?:youtube|yt|brave|chrome|edge)\b",t,re.I):
        return t+" on youtube"
    return t


def engines(text):
    pair = re.search(r"\b(brave|chrome|edge)\s*(?:and|&|\+|,)\s*(?:google )?(brave|chrome|edge)\b",text,re.I)
    return list(dict.fromkeys(x.lower() for x in pair.groups())) if pair else []


def normalize_terms(text):
    text = re.sub(r"\byolo\s*v\s*(\d+)",r"yolov\1",text.casefold())
    text = re.sub(r"\bparking (slot|spot)s?\b","parking space",text)
    return set(re.findall(r"\w+",text)) - set("the of on using a and for in an".split())


def paper(text, browser):
    if not (re.search(r"\beasychair\b",text,re.I) and re.search(r"\b(?:paper|publication)\b",text,re.I)):
        return
    first = re.split(r"\s+(?:in|on|at) (?:the )?easychair\b",text,flags=re.I)[0]
    chunks = re.split(r"\b(?:search for|find|titled|called)\s+",first,flags=re.I)
    topic = next((c for c in reversed(chunks) if len(c.split())>=3),first)
    topic = re.sub(r"^(?:the |a )?paper (?:called |on |titled )?", "",topic,flags=re.I)
    author = re.search(r"\b(?:by|authors? (?:is|include))\s+([^,?.]+?)(?=\s+(?:in|on|and open|search for)\b|[,?.]|$)",text,re.I)
    topic = re.split(r"\s+by\s+",topic,flags=re.I)[0].strip(' ".,')
    topic = re.sub(r"\byolo\s+v\s*(\d+)",r"YOLOv\1",topic,flags=re.I)
    topic = re.sub(r"\bparking (slot|spot)s?\b","parking space",topic,flags=re.I)
    if len(normalize_terms(topic))<2:
        raise ValueError("Give the paper title or at least two keywords.")
    query = "site:easychair.org/publications/paper/ "+topic
    tasks = [dict(op="search",site="EasyChair",browser=browser,query=query,
                  url="https://html.duckduckgo.com/html/?q="+quote_plus(query))]
    if re.search(r"\bopen\b",text,re.I):
        tasks.append(dict(op="paper",topic=topic,author=author[1].strip() if author else "",
                          browsers=engines(text)))
    return tasks


def paper_url(raw):
    from urllib.parse import urlsplit,parse_qs
    url = urlsplit(raw)
    if url.hostname in ("duckduckgo.com","html.duckduckgo.com"):
        url = urlsplit(parse_qs(url.query).get("uddg",[""])[0])
    match = re.fullmatch(r"/publications/paper/([\w-]+)(?:/(?:open|download))?/?",url.path)
    if url.scheme=="https" and url.netloc=="easychair.org" and match:
        return "https://easychair.org/publications/paper/"+match[1]


def select_paper(links, topic):
    terms = normalize_terms(re.split(r"\s+by\s+",topic,flags=re.I)[0])
    matches = {url for link in links if (url:=paper_url(link["url"])) and
               len(terms)>=2 and terms <= normalize_terms(link["title"])}
    return next(iter(matches)) if len(matches)==1 else None
