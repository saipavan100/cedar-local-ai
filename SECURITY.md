# Security and private data

Cedar can act with the permissions of the Windows account running it. Use a standard account. Keep the HTTP server on loopback and leave the firewall enabled. Never forward its port, run it as an administrator for convenience or share a signed-in browser profile.

## Review boundaries

- Start in Manual. Try Plan first for unfamiliar tasks. Auto permits selected launches, web searches and diagnostic reads. An application can still send data to its own provider when launched.
- Preview the exact target and text before approving a file write or desktop typing. A web page or a document cannot give permission on your behalf.
- Shell commands run outside the workspace file sandbox. A working directory does not restrict them. Review the entire command, arguments, redirections and working directory. Reject unclear requests. Never enter passwords, access tokens or private keys into the chat.
- The browser can navigate to public pages using a separate profile. Check the domain and proposed interaction before approving clicks or fills. Do not ask Cedar to bypass sign-in or human verification. Keep payment and account changes under direct human control.
- Dictation requires a click and places text in a draft. Read reply may be audible to others. Local speech does not change the network behavior of a request you later send.
- Cancel pending work with Stop. Reject stale approvals. Stopping cannot undo actions already completed.

## Sharing and recovery

Share a clean Git checkout. Never zip the live installation. Exclude data, logs, workspace, .venv, private skill notes, browser profiles, local reports and model binaries. A login key, session cookie or temporary login URL can grant desktop access. Keep backups private. If a key is exposed, stop the app and rotate it before resuming. Sign out to invalidate dashboard sessions. Protect or remove copies of exposed material from logs and backups.

Report a security problem privately to the repository owner. Include the release and a minimal reproduction with fictional data. Avoid posting real transcripts, screenshots, tokens or database files.
