"""Coding assistant: prompts the local model with optional file context.
Files are read only inside allowed workspace roots (see FileAgent)."""
from api.ollama_client import OllamaClient
from agents.file_agent import FileAgent

OPTS = {"num_predict": 768}


class CodingAgent:
    def __init__(self, client: OllamaClient = None):
        self.client = client or OllamaClient()
        self.files = FileAgent()

    def ask(self, prompt: str, file_path: str = None) -> str:
        if file_path:
            prompt = f"File: {file_path}\n```\n{self.files.read_file(file_path)}\n```\n\n{prompt}"
        return self.client.generate(prompt, options=OPTS).get("response", "").strip()

    def explain_code(self, code: str) -> str:
        return self.ask(f"Explain this code concisely. State what it does, inputs, outputs, and any risks:\n```\n{code}\n```")

    def fix_bug(self, code: str) -> str:
        return self.ask(f"This code has a bug. Identify the bug first, then give the corrected code:\n```\n{code}\n```")

    def generate_code(self, description: str, language: str = "Python") -> str:
        return self.ask(f"Write a complete, runnable {language} program: {description}")

    def generate_tests(self, code: str, language: str = "Python") -> str:
        return self.ask(f"Write unit tests for this {language} code:\n```\n{code}\n```")

    def review_diff(self, diff: str) -> str:
        return self.ask(f"Review this git diff. List bugs, risks, and suggested fixes:\n```\n{diff}\n```")

    def explain_error(self, log: str) -> str:
        return self.ask(f"Explain the cause of this build/runtime failure and how to fix it:\n```\n{log}\n```")
