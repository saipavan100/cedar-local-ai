"""One-shot local Windows speech. No free-form shell input or microphone service."""
import base64
import os
import subprocess
import sys
import threading
import time
from pathlib import Path
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

from agents import jobs


def _local_request(request: Request):
    # install_auth protects /settings/*, including requests made with a session cookie.
    if request.url.hostname not in {"127.0.0.1", "localhost", "::1"}:
        raise HTTPException(403, "Voice is available only on this computer.")
    if request.headers.get("x-cedar-voice") != "1" or request.headers.get("origin") != str(request.base_url).rstrip("/"):
        raise HTTPException(403, "Use voice from the Cedar dashboard.")


router = APIRouter(prefix="/settings/voice", dependencies=[Depends(_local_request)])
_audio = threading.Lock()


class VoiceJob(BaseModel):
    id: UUID


class Reply(VoiceJob):
    text: str = Field(min_length=1, max_length=600)


_COMMON = r"""
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)
try { Add-Type -AssemblyName System.Speech } catch { exit 10 }
"""
_DICTATE = _COMMON + r"""
$mic = $null
try {
    $english = [System.Speech.Recognition.SpeechRecognitionEngine]::InstalledRecognizers() |
        Where-Object { $_.Culture.TwoLetterISOLanguageName -eq 'en' } |
        Sort-Object { $_.Culture.Name -ne [Globalization.CultureInfo]::CurrentCulture.Name } |
        Select-Object -First 1
    if (!$english) { exit 11 }
    $mic = [System.Speech.Recognition.SpeechRecognitionEngine]::new($english)
    $mic.LoadGrammar([System.Speech.Recognition.DictationGrammar]::new())
    $mic.BabbleTimeout = [TimeSpan]::FromSeconds(5)
    $mic.SetInputToDefaultAudioDevice()
    $phrase = $mic.Recognize([TimeSpan]::FromSeconds(8))
    if (!$phrase) { exit 12 }
    [Console]::WriteLine($phrase.Text)
} catch { exit 13 } finally { if ($mic) { $mic.Dispose() } }
"""
_SPEAK = _COMMON + r"""
$voice = $null
try {
    $text = [Text.Encoding]::UTF8.GetString([Convert]::FromBase64String([Console]::In.ReadToEnd()))
    $voice = [System.Speech.Synthesis.SpeechSynthesizer]::new()
    $voice.SetOutputToDefaultAudioDevice()
    $voice.Speak($text)
} catch { exit 14 } finally { if ($voice) { $voice.Dispose() } }
"""
_ERRORS = {
    10: "Windows desktop speech is unavailable. You can still type.",
    11: "No offline English recognizer found. Add English speech in Windows language settings.",
    12: "No words detected. Check the default microphone and try again.",
    13: "Check your default microphone, desktop microphone permission and English speech pack.",
    14: "Check your Windows playback device and installed desktop voices.",
}


def _powershell():
    if sys.platform != "win32":
        raise HTTPException(503, _ERRORS[10])
    return str(Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32/WindowsPowerShell/v1.0/powershell.exe")


def _run(job: VoiceJob, script: str, text: str = "") -> str:
    if not _audio.acquire(blocking=False):
        raise HTTPException(409, "Cedar is already using voice. Stop it or wait for it to finish.")
    token = None
    key = ("speech", str(job.id))
    try:
        token = jobs.start(key)
        jobs.check()
        command = [_powershell(), "-NoLogo", "-NoProfile", "-NonInteractive", "-EncodedCommand",
                   base64.b64encode(script.encode("utf-16le")).decode("ascii")]
        deadline = time.monotonic() + (65 if text else 18)
        with subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                              stderr=subprocess.DEVNULL, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)) as proc:
            try:
                payload = base64.b64encode(text.encode("utf-8"))
                while time.monotonic() < deadline:
                    jobs.check()
                    try:
                        output, _ = proc.communicate(input=payload, timeout=.15)
                        break
                    except subprocess.TimeoutExpired:
                        payload = None
                else:
                    raise HTTPException(504, "Voice timed out. Try a shorter phrase.")
                jobs.check()
                if proc.returncode:
                    raise HTTPException(503, _ERRORS.get(proc.returncode, _ERRORS[10]))
                return output.decode("utf-8", errors="replace").strip()
            finally:
                if proc.poll() is None:
                    proc.kill()
    except jobs.Stopped:
        raise HTTPException(409, "Voice stopped.") from None
    except OSError:
        raise HTTPException(503, _ERRORS[10]) from None
    finally:
        if token is not None:
            jobs.finish(key, token)
        _audio.release()


@router.post("/dictate")
def dictate(job: VoiceJob):
    text = _run(job, _DICTATE)
    if not text:
        raise HTTPException(422, _ERRORS[12])
    return {"text": text}


@router.post("/speak")
def speak(job: Reply):
    if not job.text.strip():
        raise HTTPException(422, "Choose a reply with text.")
    _run(job, _SPEAK, job.text)
    return {"spoken": True}


@router.post("/stop")
def stop(job: VoiceJob):
    jobs.cancel(("speech", str(job.id)))
    return {"stopping": True}
