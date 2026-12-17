"""Compare installed Cedar models without executing any tool."""
import sys
from time import perf_counter
from unittest.mock import patch
from agents.agent_loop import run_agent
from api.ollama_client import OllamaClient

cases = [
    ("opne brave and search for python docs", "brave", "python docs"),
    ("Chrome lo Hyderabad weather search chey", "chrome", "Hyderabad weather"),
    ("Brave లో తెలుగు పాటలు వెతుకు", "brave", "తెలుగు పాటలు"),
    ("What is the difference between Brave and Chrome?", None, None),
    ("Don't open Chrome. Explain what a browser does.", None, None),
]

for name in sys.argv[1:]:
    client = OllamaClient(model=name)
    score = 0
    for prompt, browser, topic in cases:
        start = perf_counter()
        with patch("agents.agent_loop.call_tool", return_value={"status":"awaiting_approval","message":"simulation"}) as tool:
            try:
                response = run_agent(client, prompt)
            except Exception as error:
                print(name, str(error)[:180])
                break
            ok = not tool.called and bool(response["answer"])
            if browser:
                ok = False
                if tool.call_count == 1:
                    action, args = tool.call_args.args
                    ok = (action == "search_web" and args.get("browser") == browser
                          and args.get("query", "").casefold() == topic.casefold())
            score += int(ok)
            print(name, round(perf_counter()-start, 2), "seconds", "PASS" if ok else "FAIL", ascii(prompt))
    else:
        print(name, score, "of", len(cases), "routing cases passed")
