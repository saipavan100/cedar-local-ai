"""Install reviewed Markdown reference notes. No executable hooks."""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "skills" / "local"


def destination(name):
    if not re.fullmatch(r"[a-z][a-z0-9_-]{0,39}", name):
        raise ValueError("Use a lowercase skill name, for example git-review.")
    return ROOT / (name + ".md")


def read_note(path):
    with path.open("rb") as f:
        data = f.read(8193)
    if len(data) > 8192 or not data.strip() or b"\0" in data:
        raise ValueError("Provide a nonempty UTF-8 note up to 8192 bytes.")
    return data.decode("utf-8-sig")


def resolve(text):
    if not text.startswith("/skill "):
        return text, ""
    parts = text.split(maxsplit=2)
    if len(parts) != 3:
        raise ValueError("Use /skill name followed by your request.")
    path = destination(parts[1])
    if not path.is_file() or path.is_symlink():
        raise ValueError("Skill unavailable.")
    return parts[2], read_note(path)


def install(name, source):
    if source.suffix.lower() != ".md":
        raise ValueError("Only Markdown notes are supported.")
    install_text(name, read_note(source))


def install_text(name, note):
    target = destination(name)
    if name in {"con", "prn", "aux", "nul"} or re.fullmatch(r"(com|lpt)[0-9]", name):
        raise ValueError("Reserved name.")
    if not note.strip() or len(note.encode("utf-8")) > 8192 or "\0" in note:
        raise ValueError("Provide a nonempty Markdown note up to 8192 bytes.")
    ROOT.mkdir(parents=True, exist_ok=True)
    with target.open("x", encoding="utf-8") as f:
        f.write(note)


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("name")
    parser.add_argument("source", type=Path)
    args = parser.parse_args()
    install(args.name, args.source)
