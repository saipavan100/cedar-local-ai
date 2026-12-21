@echo off
setlocal
cd /d "%~dp0"
"%WINDIR%\Microsoft.NET\Framework64\v4.0.30319\csc.exe" /nologo /target:winexe /out:Cedar.exe /win32icon:cedar.ico /resource:host.py,host.py /reference:Microsoft.CSharp.dll Cedar.cs
exit /b %errorlevel%
