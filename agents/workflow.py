"""Explicit user checklists. Only independent app launches run concurrently."""
from concurrent.futures import ThreadPoolExecutor
from contextvars import copy_context
import re
import uuid

from agents import approvals, desktop_automation as desktop, jobs

ACTION = r"(?:open|launch|start|stop|restart|search|find|look up|play|check|show|get|list|run|inspect|install|verify|summari[sz]e|read|create|write|build|test|compare|visit|go to|/run)\s+"
ORDER = r"(?:(?:and\s+)?then|next|after\s+that|finally)"
LAUNCH_OR_CHECK = r"(?:open|launch|start|check|show|list|inspect|verify|get)\s+"


def clean(line):
    if line.strip().startswith("/run "):
        return line.strip()
    line = re.sub(r"^\s*(?:[-*] |\d+[.)]\s*)?", "", line).strip().rstrip("., ")
    if len(line)>1 and line[0] in "\"'\u201c" and line[-1] in "\"'\u201d":
        line = line[1:-1].strip()
    line = re.sub(r"^(?:(?:please|can you|can u|could you|could u|would you)\s+)*","",line,flags=re.I)
    return re.sub(r"^first,?\s+(?="+LAUNCH_OR_CHECK+")", "", line, flags=re.I)


def app_names(line):
    match = re.fullmatch(r"(?:open|launch|start)\s+(.+)",line,re.I)
    if not match:
        return []
    raw = re.sub(r"\s+(?:all )?(?:together|simultaneously|at (?:the same time|once|a time)|in parallel)$","",match[1].rstrip("?"),flags=re.I)
    if re.search(r"\band\b|,|&", raw, re.I):
        raw = re.sub(r"^(?:both|all of these apps:?)\s+", "", raw, flags=re.I)
    if re.fullmatch(r'(?:"[^"]+"\s*){2,}',raw):
        raw=", ".join(re.findall(r'"([^"]+)"',raw))
    parts = re.split(r"\s*(?:,\s*(?:and\s+)?|&|\s+and\s+(?:also\s+)?)\s*",raw,flags=re.I)
    names = []
    for part in parts:
        part = re.sub(r"^(?:open|launch|start)\s+","",part,flags=re.I).strip(" \"'\u201c\u201d")
        if re.match(ACTION,part,re.I) or not re.fullmatch(r"[\w .+-]{1,70}",part) or re.search(r"\b(?:then|with|in|and|or|for|if|using|on|from|to|it|that|this|minikube|search|check|play|run|show|list|find|visit)\b",part,re.I):
            return []
        names.append(desktop.ALIASES.get(part.lower(),part))
    return names


def _clauses(line):
    """Keep quotations, shell input and free-form browser queries intact."""
    if not re.match(LAUNCH_OR_CHECK,line,re.I) or any(c in line for c in "\"'\u2018\u2019\u201c\u201d\x60|$"):
        return [line]
    if re.search(r"\b(?:search|play|find|look up|type|write|run|visit|read)\s",line,re.I):
        return [line]
    # Only independent commands qualify. A browser instruction such as
    # "open Brave and search for ..." stays with the browser agent.
    separator = (r"(?:;\s*|[, .]\s*"+ORDER+r",?\s+|"
                 r",?\s+and\s+(?:also\s+)?(?=(?:check|inspect|verify|list|show)\s))")
    clauses = re.split(separator+r"(?=(?:please\s+)?"+ACTION+r")",line,flags=re.I)
    return [clean(c) for c in clauses]


def parse(text):
    if text.lstrip().startswith(("/run ","/skill ")) or chr(96)*3 in text or re.search(r"\b(?:never|unless|if|don['\u2019]t|do not|not|without|except|instead of)\b",text,re.I):
        return []
    lines = [clean(l) for l in text.splitlines() if l.strip()]
    if not lines:
        return []
    if re.fullmatch(r"(?:open|launch)(?: (?:these|the following|all))?(?: apps| applications)?(?: simultaneously| together| at once)?:?",lines[0],re.I):
        lines = ["open "+l if not re.match(ACTION,l,re.I) else l for l in lines[1:]]
    if len(lines)==1:
        quoted = re.findall(r'"([^"]+)"',text)
        if len(quoted)>1 and not re.sub(r'"[^"]+"|[\s,;]',"",text):
            lines = [clean(q) for q in quoted]
    ordered = bool(re.search(r"\b"+ORDER+r"\b",text,re.I))
    clauses = []
    for index, line in enumerate(lines):
        if index:
            line = re.sub(r"^"+ORDER+r",?\s+", "", line, flags=re.I)
        clauses.extend(_clauses(line))
    lines = clauses
    if len(lines)>1 and re.fullmatch(r"(?:open|launch) [\w .+-]+",lines[0],re.I):
        lines = [lines[0]] + ["open "+l if l.lower() in desktop.ALIASES else l for l in lines[1:]]
    if not lines or not all(re.match(ACTION,l,re.I) for l in lines):
        return []
    groups = []
    for line in lines:
        names = app_names(line)
        if names:
            if groups and isinstance(groups[-1],list) and not ordered:
                groups[-1].extend(names)
            else:
                groups.append(names)
        else:
            groups.append(line)
    count = sum(len(g) if isinstance(g,list) else 1 for g in groups)
    if count > 16:
        raise ValueError("Please split this request into groups of up to 16 tasks. Nothing ran.")
    return groups if count>1 else []


def _resolve(names):
    """Resolve every target before offering approval or starting a process."""
    items, errors = [], []
    for name in dict.fromkeys(names):
        jobs.check()
        try:
            item = desktop.resolve_app(name)
            if item["appid"] and item["app"].casefold()!=name.casefold():
                raise ValueError("Use the exact installed app name.")
            items.append(item)
        except (ValueError,OSError,RuntimeError) as exc:
            errors.append(name+" - "+str(exc)[:140])
    if errors:
        raise ValueError("No apps launched. Check these names:\n"+"\n".join(errors))
    return items


def launch(names,mode,*,resolved=None):
    items = _resolve(names) if resolved is None else resolved
    label = "open "+", ".join(i["app"] for i in items)

    def start(item):
        jobs.check()
        try:
            desktop.launch_action(item)
            return True, item["app"]+" - launch requested"
        except (ValueError,OSError,RuntimeError) as exc:
            return False,item["app"]+" - "+str(exc)[:140]

    def execute():
        with ThreadPoolExecutor(max_workers=4) as pool:
            futures = [pool.submit(copy_context().run,start,i) for i in items]
            outcomes = [f.result() for f in futures]
        failed = any(not ok for ok,_ in outcomes)
        return {"message":"\n".join(msg for _,msg in outcomes),"exit_code":int(failed)}
    if mode=="plan":
        result = {"status":"planned","message":label}
    elif mode=="manual" and items:
        result = approvals.queue("workflow",label,execute)
    else:
        result = execute()
    return {"answer":result["message"],"steps":[{"tool":"launch_apps","args":{"apps":names},"result":result}]}


def run(groups,mode,route,save):
    """Resume a dependent chain only after the previous tool returned."""
    uid = uuid.uuid4().hex
    labels = ["Open "+", ".join(g) if isinstance(g,list) else g for g in groups]
    states = ["Pending"]*len(labels)
    outputs = [""]*len(labels)

    def snapshot():
        return "\n".join(f"{i+1}. {states[i]} - {label[:180]}"+("\n"+outputs[i][:800] if outputs[i] else "")
                         for i,label in enumerate(labels))

    def mark(i,state,message=""):
        states[i],outputs[i]=state,message
        save(uid,snapshot())

    def failed(r):
        return (r.get("error") or r.get("exit_code") or r.get("incomplete")
                or r.get("verified") is False
                or r.get("status") in {"failed","denied","rejected","unverified","cancelled","stopped"})

    # Resolve all listed applications up front, including later groups.
    # A typo at the end of the request must not run earlier steps.
    prepared = {}
    for i, group in enumerate(groups):
        if isinstance(group, list):
            try:
                prepared[i] = _resolve(group)
            except ValueError as exc:
                mark(i,"Incomplete",str(exc))
                return {"answer":snapshot(),"steps":[],"next_action":None}

    def attach(i,action):
        with approvals.LOCK:
            item=approvals.PENDING[action["action_id"]]
            original=item["run"]
            def resume():
                jobs.check()
                mark(i,"Running")
                try:
                    result=original()
                    if result.get("next_action"):
                        attach(i,result["next_action"])
                        mark(i,"Waiting for approval",result.get("message",""))
                        return result
                    if failed(result):
                        mark(i,"Incomplete",str(result.get("message") or result.get("error")))
                        return {**result,"message":snapshot(),"incomplete":True}
                    mark(i,"Finished",result.get("message") or str(result.get("status","")))
                except Exception:
                    mark(i,"Interrupted")
                    raise
                outcome=advance(i+1)
                result["message"]=outcome["answer"]
                result["incomplete"]="Incomplete" in states
                if outcome.get("next_action"):
                    result["next_action"]=outcome["next_action"]
                return result
            item.update(run=resume,kind="workflow",reject=lambda:mark(i,"Rejected"))
            action["kind"]="workflow"

    def advance(index):
        steps=[]
        waiting=None
        for i in range(index,len(groups)):
            jobs.check(f"Task {i+1} of {len(groups)}")
            mark(i,"Running")
            try:
                g=groups[i]
                result=launch(g,mode,resolved=prepared[i]) if isinstance(g,list) else route(g,labels[:i][::-1],"\n".join(labels[n]+": "+states[n] for n in range(i))[-1200:])
                jobs.check()
                steps.extend(result["steps"])
                results=[s["result"] for s in result["steps"]]
                pending=[r for r in results if r.get("action_id")]
                if len(pending)==1:
                    waiting=pending[0]
                    attach(i,waiting)
                    mark(i,"Waiting for approval",result["answer"])
                    break
                if pending:
                    mark(i,"Review separate actions",result["answer"])
                    break
                if mode=="plan":
                    mark(i,"Planned",result["answer"])
                elif failed(result) or any(failed(r) for r in results) or not results and not result.get("verified"):
                    mark(i,"Incomplete",result["answer"])
                    break
                else:
                    mark(i,"Finished",result["answer"])
            except jobs.Stopped:
                mark(i,"Stopped")
                raise
            except Exception as exc:
                mark(i,"Incomplete",str(exc)[:240])
                break
        return {"answer":snapshot(),"steps":steps,"next_action":waiting}
    return advance(0)
