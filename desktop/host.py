# Embedded in Cedar.exe. The Windows launcher passes this source to Python -c.
import base64
import ctypes
import json
import os
import secrets
import socket
import subprocess
import sys
import threading
import time
import urllib.request
from pathlib import Path

import win32api
import win32con
import win32event
import win32gui
import win32job
import win32process

root = Path.cwd()
data = root / 'data'
local = Path(os.environ['LOCALAPPDATA'])
http = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def port_socket(port=0):
    s = socket.socket()
    s.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
    s.bind(('127.0.0.1', port))
    return s


def start_model():
    exe = local / 'Programs/Ollama/ollama.exe'
    if not exe.is_file():
        exe = Path.home() / 'AppData/Local/Programs/Ollama/ollama.exe'
    if not exe.is_file():
        raise RuntimeError('Install Ollama first.')
    with port_socket() as s:
        address = 'http://127.0.0.1:' + str(s.getsockname()[1])
    os.environ['OLLAMA_HOST'] = address
    job = win32job.CreateJobObject(None, '')
    limits = win32job.QueryInformationJobObject(job, win32job.JobObjectExtendedLimitInformation)
    limits['BasicLimitInformation']['LimitFlags'] |= win32job.JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
    win32job.SetInformationJobObject(job, win32job.JobObjectExtendedLimitInformation, limits)
    # Only the private inference server and its model runners belong to this job.
    proc, thread, _, _ = win32process.CreateProcess(str(exe), 'ollama.exe serve',
        None, None, False, win32con.CREATE_SUSPENDED | subprocess.CREATE_NO_WINDOW,
        None, str(exe.parent), win32process.STARTUPINFO())
    try:
        win32job.AssignProcessToJobObject(job, proc)
        win32process.ResumeThread(thread)
        for _ in range(80):
            if win32event.WaitForSingleObject(proc, 250) == 0:
                raise RuntimeError('Private Ollama server stopped during startup.')
            try:
                with http.open(address + '/api/tags',timeout=1) as r:
                    if isinstance(json.load(r).get('models'), list):
                        return job
            except (ValueError, OSError):
                pass
        raise RuntimeError('Private Ollama server timed out.')
    except BaseException:
        if win32event.WaitForSingleObject(proc,0) != 0:
            win32api.TerminateProcess(proc,1)
        job.Close()
        raise


def window(pid):
    found = []
    def visit(hwnd, _):
        if (win32process.GetWindowThreadProcessId(hwnd)[1] == pid
                and win32gui.IsWindowVisible(hwnd)
                and win32gui.GetClassName(hwnd) == 'Chrome_WidgetWin_1'):
            found.append(hwnd)
        return True
    win32gui.EnumWindows(visit, None)
    return found[0] if found else None


def profile():
    return local / 'Cedar' / 'Window'


def open_window(address):
    choices = [Path(os.environ['ProgramFiles']) / 'Google/Chrome/Application/chrome.exe',
               local / 'Google/Chrome/Application/chrome.exe',
               Path(os.environ['ProgramFiles(x86)']) / 'Microsoft/Edge/Application/msedge.exe']
    browser = next((p for p in choices if p.is_file()), None)
    if not browser:
        raise RuntimeError('Install Chrome or Microsoft Edge to display Cedar.')
    code = secrets.token_hex(32)
    (data / 'login_code.json').write_text(json.dumps(dict(code=code,expires=time.time()+120)))
    app = subprocess.Popen([str(browser),'--user-data-dir='+str(profile()),
        '--no-first-run','--no-default-browser-check','--disable-background-mode',
        '--disable-session-crashed-bubble','--app='+address+'/auth/open?code='+code],
        stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    for _ in range(150):
        hwnd = window(app.pid)
        if hwnd:
            return hwnd, app
        if app.poll() is not None:
            break
        time.sleep(.2)
    raise RuntimeError('Cedar window did not start. Close any existing Cedar app window and retry.')


def main(smoke=False):
    import uvicorn
    data.mkdir(exist_ok=True)
    key = data / 'api_auth_key.txt'
    if not smoke and not key.exists():
        with key.open('xb') as f:
            f.write(base64.b64encode(secrets.token_bytes(32)))
    legacy = False
    try:
        sock = port_socket(0 if smoke else 8080)
    except OSError:
        legacy = True
        sock = port_socket()
    address = 'http://127.0.0.1:'+str(sock.getsockname()[1])
    job = start_model()
    try:
        if smoke:
            import tempfile
            from memory import manager
            test_data = tempfile.TemporaryDirectory()
            original = manager.MemoryManager
            class TestMemory(original):
                def __init__(self):
                    super().__init__(db_path=Path(test_data.name) / 'check.db')
            manager.MemoryManager = TestMemory
        from api.server import app, ollama_client
        from agents import jobs
        server = uvicorn.Server(uvicorn.Config(app,host='127.0.0.1',access_log=False,
                            timeout_graceful_shutdown=5))
        worker = threading.Thread(target=server.run,kwargs={'sockets':[sock]},daemon=True)
        worker.start()
        try:
            for _ in range(200):
                if server.started:
                    break
                if not worker.is_alive():
                    raise RuntimeError('Cedar server stopped before startup.')
                time.sleep(.1)
            with http.open(address+'/ready',timeout=4) as r:
                if json.load(r).get('service')!='cedar':
                    raise RuntimeError('Cedar did not become ready.')
            if smoke:
                if ollama_client.host != os.environ['OLLAMA_HOST']:
                    raise RuntimeError('Private model endpoint mismatch.')
                ollama_client.inventory()
                print('READY',address,os.environ['OLLAMA_HOST'],flush=True)
                return
            if legacy:
                ctypes.windll.user32.MessageBoxW(0,
                    'Another server already uses port 8080. This window uses a separate port. Closing it stops only this copy. Restart Windows once to clear the old manually started Cedar server.',
                    'Cedar',64)
            hwnd, browser = open_window(address)
            print('WINDOW',hwnd,flush=True)
            while win32gui.IsWindow(hwnd) and browser.poll() is None:
                if not worker.is_alive():
                    raise RuntimeError('Cedar stopped unexpectedly.')
                time.sleep(.3)
        finally:
            with jobs.lock:
                for task in jobs.running.values():
                    task.stop.set()
            server.should_exit = True
            worker.join(7)
    finally:
        sock.close()
        job.Close()
    if not smoke:
        os._exit(0)


if __name__ == '__main__':
    main('--check' in sys.argv)
