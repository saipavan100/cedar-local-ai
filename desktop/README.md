# Cedar for Windows

Run build-desktop.cmd on Windows with .NET Framework 4.8. The resulting Cedar.exe contains the Python host and icon. Put the executable in the installation folder containing .venv or use the default installation at C:\LocalAI. Requires the Cedar Python environment with pywin32, a per-user Ollama installation and Chrome or Edge.

Open Cedar.exe to create a desktop shortcut and launch the app. Keep the executable in place. Double-clicking again restores the window. Minimize keeps the app running. Close the main window to cancel active requests and shut down the private API and model runtime. A closed window cannot undo completed actions. Independent apps launched by Cedar remain open.

There is no scheduled startup. A separately started API on port 8080 remains separate. Restart Windows once after switching from a manual launch. If Ollama starts separately with Windows, its own tray process may still be present. Cedar uses the existing model files through a private server. It does not stop other users of Ollama.

Run Cedar.exe --check for a backend lifecycle test with a temporary database and ephemeral ports. See Cedar-check.log in the Windows temporary directory. Normal launch diagnostics use data/desktop.log.
