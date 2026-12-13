# code_generation

**Purpose:** Generate code in response to natural language prompts.

**When to use:**
- User requests Python/Java/other language code
- Code explanation, bug fixing, or test generation
- Must pass prompt + context to OllamaClient.generate()

**Security gates:**
- OPTS = {"num_predict": 768} for code model
- No external API keys needed (fully offline)
- Generated code reviewed before execution

**See also:** `C:\LocalAI\agents\coding_agent.py`