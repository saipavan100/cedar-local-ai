"""Terminal requests use new processes under the Cedar user's identity."""
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import time

from agents import approvals, jobs

ROOT = Path(__file__).resolve().parents[1]
KNOWN = ("kubectl", "minikube", "helm", "docker", "git", "python", "pip", "node", "npm",
         "dotnet", "java", "go", "winget", "choco", "wsl", "ollama", "pwsh", "powershell", "cmd")
SENSITIVE = re.compile(r"(?i)(?:bearer\s+\S+|(?:password|passwd|api[_-]?key|secret|token|authorization)[\"']?\s*[:= ]\s*\S+|-----BEGIN .*PRIVATE KEY-----)")


def cli(name):
    # Never resolve from the current folder or a relative PATH entry.
    for folder in os.get_exec_path():
        root = Path(folder.strip('"'))
        if root.is_absolute():
            candidate = root / (name + ".exe")
            if candidate.is_file():
                return str(candidate)
    raise ValueError(f"{name} was not found on Cedar's PATH. Restart Cedar after installing it.")


def run_process(argv, cwd, timeout=20):
    jobs.check("Running " + Path(argv[0]).name)
    with tempfile.TemporaryFile() as out, tempfile.TemporaryFile() as err:
        proc = subprocess.Popen(argv, shell=False, stdin=subprocess.DEVNULL, stdout=out,
                                stderr=err, cwd=cwd, creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
        try:
            deadline = time.monotonic() + timeout
            while proc.poll() is None:
                jobs.check()
                if time.monotonic() > deadline:
                    raise ValueError(f"Timed out after {timeout}s. Completion unverified.")
                if out.tell()+err.tell() > 8_000_000:
                    raise ValueError("Output limit reached. Narrow the request.")
                time.sleep(.1)
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.wait()
        def read(stream):
            stream.seek(0)
            raw = stream.read(8_000_001)
            if len(raw)>8_000_000:
                raise ValueError("Output too large to verify.")
            return raw.decode("utf-16" if raw.startswith(b'\xff\xfe') else "utf-8","replace").strip()
        return proc.returncode,read(out),read(err)


def clean(text):
    return "\n".join("[sensitive line omitted]" if SENSITIVE.search(line) else line
                     for line in text.splitlines())[:5000]


def invoke(name, *args):
    code,out,err = run_process([cli(name),*args],ROOT)
    if code:
        detail = clean(err or out or f"{name} exited with code {code}")
        if "dockerdesktoplinuxengine" in detail.casefold() and "cannot find" in detail.casefold():
            detail = "Docker Desktop Linux engine is unavailable. Start Docker Desktop and wait for the engine to be ready."
        elif "unable to connect to the server" in detail.casefold():
            detail = detail.splitlines()[-1]
        raise ValueError(detail[-500:])
    return out


def cluster(text):
    words = set(re.findall("[a-z0-9-]+", text.lower()))
    context = "minikube" if "minikube" in words else invoke("kubectl","config","current-context").strip()
    if not context:
        raise ValueError("No current Kubernetes context.")
    namespace = re.search(r"\bnamespace\s+([a-z0-9][a-z0-9-]*)",text,re.I)
    ns = namespace[1].lower() if namespace else None
    lines = [f"**Kubernetes context** {context}"]
    errors = []
    for resource in ("pods","nodes"):
        if not {resource,resource[:-1]}.intersection(words):
            continue
        args = ["--context",context,"--request-timeout=6s","get",resource]
        if resource=="pods":
            args.extend(["--namespace",ns] if ns else ["--all-namespaces"])
            columns = "NS:.metadata.namespace,NAME:.metadata.name,PHASE:.status.phase"
        else:
            columns = 'NAME:.metadata.name,READY:.status.conditions[?(@.type=="Ready")].status'
        try:
            raw = invoke("kubectl",*args,"--no-headers","-o","custom-columns="+columns)
            rows = [line.split() for line in raw.splitlines() if line.strip()]
            if any(len(row)!=(3 if resource=="pods" else 2) for row in rows):
                raise ValueError("Unexpected kubectl output. Count unavailable.")
            if resource=="pods":
                running=sum(row[-1]=="Running" for row in rows)
                lines.append(f"**Pods** {len(rows)} total, {running} Running ({ns or 'all namespaces'})")
            else:
                ready=sum(row[-1]=="True" for row in rows)
                lines.append(f"**Nodes** {len(rows)} total, {ready} Ready")
            if {"list","show","names"}.intersection(words) and rows:
                lines.extend(["    " + "  ".join(row) for row in rows[:20]])
                if len(rows)>20:
                    lines.append("Showing the first 20.")
        except (ValueError,OSError) as exc:
            lines.append(f"**{resource.title()}** Count unavailable.")
            errors.append(str(exc))
            if "refused" in str(exc).lower() or "unable to connect" in str(exc).lower():
                if resource=="pods" and {"node","nodes"}.intersection(words):
                    lines.append("**Nodes** Count unavailable.")
                break
    if errors:
        lines.append(errors[0])
        if context=="minikube":
            try:
                lines.append(invoke("minikube","status","-p","minikube")[:450])
            except (ValueError,OSError) as exc:
                if "docker" in str(exc).lower():
                    lines.append("Minikube cannot reach Docker. Check Docker Desktop and its Linux engine, then check the minikube profile.")
                else:
                    lines.append(clean(str(exc)))
    return "\n".join(lines)


def wants_terminal(text):
    return bool(re.match(r"^(?:(?:can|could) (?:you|u) |please )?(?:run (?:a |the )?(?:command|terminal)|(?:install|upgrade|uninstall) (?!docker\b|git\b|vs code\b)|(?:check|list|show|start|stop|restart|get) (?:my |the )?(?:kubectl|kubernetes|minikube|docker containers|docker engine|helm|git status|npm|pip|wsl|windows services|running processes)\b)",text.strip(),re.I))


def diagnostic(text):
    t=text.lower().strip()
    if re.search(r"\b(?:install|start|stop|restart|delete|remove|deploy|apply|scale|update|create|upgrade|kill|uninstall)\b",t):
        return None
    if re.search(r"\b(?:pods?|nodes?)\b",t) and re.search(r"\b(?:minikube|kubernetes|k8s|kubectl|pods?)\b",t) and re.search(r"\b(?:check|count|many|show|list|get|running|status|number|total)\b",t):
        return "cluster"
    if re.search(r"\b(?:docker|minikube)\b",t) and re.search(r"\b(?:running|status|check|list|how many|show)\b",t):
        if "minikube" in t:
            return "minikube"
        return "containers" if "container" in t or "docker ps" in t else "docker"
    if re.fullmatch(r"(?:list|show|discover)(?: my)? (?:installed |available )?(?:cli tools|terminal tools|command line tools)[?.]?",t):
        return "inventory"
    return None


def inspect(kind,text):
    if kind=="cluster":
        return cluster(text)
    if kind=="minikube":
        return clean(invoke("minikube","status","-p","minikube"))
    if kind=="containers":
        data=invoke("docker","ps","--format","{{.Names}}  {{.Status}}")
        return f"**Running containers** {len(data.splitlines())}\n"+clean(data)
    if kind=="docker":
        return "Docker engine version " + invoke("docker","info","--format","{{.ServerVersion}}")
    return "\n".join(f"{name}    {path}" for name in KNOWN if (path:=shutil.which(name)))


def response(text):
    return {"answer":text,"steps":[]}


def check(kind,text,mode):
    if mode=="plan":
        return response("Plan only. Check "+kind+" using the local command line.")
    try:
        return response(inspect(kind,text))
    except (ValueError,OSError) as exc:
        return response("Check failed. "+clean(str(exc)))


def propose(client,text,shell,folder,mode):
    root=Path(folder or ROOT).resolve()
    if not root.is_dir() or not root.drive or str(root).startswith("\\\\"):
        raise ValueError("Select an existing local working directory.")
    if shell not in {"powershell","cmd","wsl","git-bash"}:
        raise ValueError("Choose PowerShell, CMD, WSL or Git Bash.")
    if text.startswith("/run "):
        command=text[5:].strip()
    else:
        prompt=("Translate the user's task into one non-interactive "+shell+" command for Windows. "
                "Respond only with a JSON object containing command. Return an empty command if unclear. "
                "No elevation, hidden scripts, encoded commands, secrets or interactive prompts. "
                "For WinGet use exact package IDs. Do not accept licensing terms on behalf of the user. "
                "Working directory: "+str(root))
        raw=client.chat([{"role":"system","content":prompt},{"role":"user","content":text}])
        try:
            command=json.loads(raw["content"])["command"].strip()
        except (KeyError,TypeError,ValueError,AttributeError):
            return response("No command was run. Please clarify the task or use /run followed by the command.")
    if not command or len(command)>1500 or not command.isprintable() or SENSITIVE.search(command):
        return response("No command was run. Use one visible command without credentials.")
    label=f"{shell} in {root}\n{command}"
    if mode=="plan":
        return response("Plan only. No command was run.\n"+label)

    def execute():
        system=Path(os.environ["SystemRoot"])/"System32"
        if shell=="powershell":
            argv=[str(system/"WindowsPowerShell/v1.0/powershell.exe"),"-NoProfile","-NonInteractive","-Command",command]
        elif shell=="cmd":
            argv=[str(system/"cmd.exe"),"/d","/c",command]
        elif shell=="wsl":
            argv=[str(system/"wsl.exe"),"--exec","sh","-lc",command]
        else:
            argv=[str(Path(cli("git")).parents[1]/"bin/bash.exe"),"--noprofile","--norc","-c",command]
        code,out,err=run_process(argv,root,timeout=300)
        result=clean(out+"\n"+err).strip() or "No output."
        return {"exit_code":code,"message":f"Exit code {code}\n{result}"}

    result=approvals.queue("terminal",label,execute)
    return {"answer":result["message"],"steps":[{"tool":"terminal","args":{},"result":result}]}
