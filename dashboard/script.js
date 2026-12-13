const promptBox = document.getElementById("prompt");
const sendButton = document.getElementById("send");
const messages = document.getElementById("messages");
const welcome = document.getElementById("welcome");
const newChatButton = document.getElementById("newChat");
const conversationList = document.getElementById("conversationList");
const conversationTitle = document.getElementById("conversationTitle");

let busy = false;
let activeConversationId = null;

function addMessage(role, content) {
    welcome.hidden = true;

    const wrapper = document.createElement("div");
    wrapper.className = `message ${role}`;

    if (role === "assistant") {
        const label = document.createElement("div");
        label.className = "message-role";
        label.textContent = "QWEN | LOCAL AI";
        wrapper.appendChild(label);
    }

    const body = document.createElement("div");
    body.textContent = content;
    wrapper.appendChild(body);
    messages.appendChild(wrapper);

    document.getElementById("chat").scrollTop =
        document.getElementById("chat").scrollHeight;

    return body;
}

function showError(message) {
    addMessage("assistant", `Error: ${message}`);
}

async function apiRequest(url, options = {}) {
    const response = await fetch(url, {
        ...options,
        headers: {
            "Content-Type": "application/json",
            ...(options.headers || {})
        }
    });

    if (!response.ok) {
        const detail = await response.text();
        throw new Error(`Server error ${response.status}: ${detail}`);
    }

    return response.json();
}

async function refreshConversationList() {
    if (!conversationList) return;

    const items = await apiRequest("/conversations");
    conversationList.replaceChildren();

    for (const item of items) {
        const button = document.createElement("button");
        button.className = "conversation-item";
        button.textContent = item.title || "New conversation";
        button.title = `${item.message_count} messages`;
        button.classList.toggle(
            "active",
            item.id === activeConversationId
        );

        button.addEventListener("click", () => openConversation(item.id));
        conversationList.appendChild(button);
    }
}

async function createConversation() {
    const result = await apiRequest("/conversations", {
        method: "POST",
        body: JSON.stringify({ title: "New conversation" })
    });

    activeConversationId = result.id;
    updateMemoryControls();
    conversationTitle.textContent = result.title || "New conversation";
    await refreshConversationList();
    return result;
}

async function openConversation(id) {
    if (busy) return;

    try {
        const conversation = await apiRequest(
            `/conversations/${encodeURIComponent(id)}`
        );

        activeConversationId = conversation.id;
        updateMemoryControls();
        refreshMemoryPanel();
        conversationTitle.textContent =
            conversation.title || "Conversation";

        messages.replaceChildren();
        welcome.hidden = conversation.messages.length > 0;

        for (const message of conversation.messages) {
            addMessage(message.role, message.content);
        }

        await refreshConversationList();
    } catch (error) {
        showError(error.message);
    }
}

async function sendMessage(text) {
    if (busy || !text.trim()) return;

    busy = true;
    promptBox.value = "";
    promptBox.style.height = "auto";
    sendButton.disabled = true;

    addMessage("user", text);
    const responseElement = addMessage("assistant", "Thinking...");
    const roleLabel = responseElement.previousElementSibling;

    try {
        if (!activeConversationId) {
            await createConversation();
        }

        const data = await apiRequest(
            `/conversations/${encodeURIComponent(activeConversationId)}/messages`,
            {
                method: "POST",
                body: JSON.stringify({ content: text })
            }
        );

        responseElement.textContent = data.response || "(Empty response)";
        conversationTitle.textContent =
            conversationTitle.textContent === "New conversation"
                ? text.slice(0, 50)
                : conversationTitle.textContent;

        await refreshConversationList();
    } catch (error) {
        if (roleLabel) roleLabel.textContent = "CONNECTION ERROR";
        responseElement.textContent = error.message;
    } finally {
        busy = false;
        updateMemoryControls();
        refreshMemoryPanel();
        sendButton.disabled = false;
        promptBox.focus();
    }
}

sendButton.addEventListener("click", () => sendMessage(promptBox.value));

promptBox.addEventListener("keydown", event => {
    if (event.key === "Enter" && !event.shiftKey) {
        event.preventDefault();
        sendMessage(promptBox.value);
    }
});

promptBox.addEventListener("input", () => {
    promptBox.style.height = "auto";
    promptBox.style.height = `${Math.min(promptBox.scrollHeight, 150)}px`;
});

newChatButton.addEventListener("click", () => {
    if (busy) return;

    activeConversationId = null;
    messages.replaceChildren();
    welcome.hidden = false;
    promptBox.value = "";
    conversationTitle.textContent = "New conversation";
    refreshConversationList().catch(error => showError(error.message));
    promptBox.focus();
});

document.querySelectorAll(".suggestion").forEach(button => {
    button.addEventListener("click", () => {
        sendMessage(button.dataset.prompt);
    });
});

refreshConversationList().catch(error => {
    console.error("Could not load conversations:", error);
});
// Phase 2C: controlled memory UI
// Model-generated content is always rendered using textContent.
const suggestMemoriesButton = document.getElementById("suggestMemories");
const memoryStatus = document.getElementById("memoryStatus");
const pendingMemories = document.getElementById("pendingMemories");
const approvedMemories = document.getElementById("approvedMemories");

function updateMemoryControls() {
    if (suggestMemoriesButton) {
        suggestMemoriesButton.disabled = !activeConversationId || busy;
    }
}

function makeMemoryText(className, text) {
    const element = document.createElement("div");
    element.className = className;
    element.textContent = text;
    return element;
}

function renderMemoryItem(item, isPending) {
    const card = document.createElement("div");
    card.className = "memory-item";

    card.appendChild(makeMemoryText("memory-content", item.content || ""));
    card.appendChild(
        makeMemoryText("memory-category", item.category || "general")
    );

    if (isPending) {
        const actions = document.createElement("div");
        actions.className = "memory-actions";

        const approve = document.createElement("button");
        approve.className = "memory-action approve";
        approve.textContent = "Approve";

        const reject = document.createElement("button");
        reject.className = "memory-action reject";
        reject.textContent = "Reject";

        approve.addEventListener("click", () => decideMemory(item.id, true));
        reject.addEventListener("click", () => decideMemory(item.id, false));

        actions.append(approve, reject);
        card.appendChild(actions);
    }

    return card;
}

async function refreshMemoryPanel() {
    if (!pendingMemories || !approvedMemories) return;

    try {
        const [proposals, facts] = await Promise.all([
            apiRequest("/memory/proposals?status=pending"),
            apiRequest("/memory/facts")
        ]);

        pendingMemories.replaceChildren();
        approvedMemories.replaceChildren();

        if (!proposals.length) {
            pendingMemories.appendChild(
                makeMemoryText("memory-empty", "No pending suggestions.")
            );
        } else {
            for (const item of proposals) {
                pendingMemories.appendChild(renderMemoryItem(item, true));
            }
        }

        if (!facts.length) {
            approvedMemories.appendChild(
                makeMemoryText("memory-empty", "No approved facts yet.")
            );
        } else {
            const seenFacts = new Set();

            for (const item of facts) {
                const key = [
                    String(item.category || "general").trim().toLowerCase(),
                    String(item.content || "").trim().replace(/\s+/g, " ").toLowerCase()
                ].join(":");

                if (seenFacts.has(key)) continue;
                seenFacts.add(key);

                approvedMemories.appendChild(renderMemoryItem(item, false));
            }
        }
    } catch (error) {
        memoryStatus.textContent = "Could not load memory: " + error.message;
    }
}

async function decideMemory(id, approved) {
    try {
        await apiRequest(
            `/memory/proposals/${encodeURIComponent(id)}/decision`,
            {
                method: "POST",
                body: JSON.stringify({ approved })
            }
        );

        memoryStatus.textContent = approved
            ? "Memory approved and saved."
            : "Suggestion rejected.";

        await refreshMemoryPanel();
    } catch (error) {
        memoryStatus.textContent = "Decision failed: " + error.message;
    }
}

if (suggestMemoriesButton) {
    suggestMemoriesButton.addEventListener("click", async () => {
        if (!activeConversationId || busy) return;

        suggestMemoriesButton.disabled = true;
        memoryStatus.textContent = "Qwen is reviewing this conversation...";

        try {
            const result = await apiRequest(
                `/conversations/${encodeURIComponent(activeConversationId)}/memory/suggest`,
                { method: "POST" }
            );

            memoryStatus.textContent =
                `${result.created} suggestion(s) created. Review before approving.`;

            await refreshMemoryPanel();
        } catch (error) {
            memoryStatus.textContent = "Suggestion failed: " + error.message;
        } finally {
            updateMemoryControls();
        }
    });
}

if (newChatButton) {
    newChatButton.addEventListener("click", () => {
        updateMemoryControls();
        refreshMemoryPanel();
    });
}

updateMemoryControls();
refreshMemoryPanel();

// Workspace approvals: reuse Cedar's existing authenticated browser session.
(() => {
    const keyInput = document.getElementById("fileApiKey");
    const connectButton = document.getElementById("fileConnect");
    const refreshButton = document.getElementById("fileRefresh");
    const status = document.getElementById("fileApprovalStatus");
    const list = document.getElementById("filePendingList");

    if (!refreshButton || !status || !list) return;

    // Remove the obsolete second API-key login interface.
    const oldForm = keyInput?.closest("form") || connectButton?.closest("form");

    if (oldForm && !oldForm.contains(list) && !oldForm.contains(refreshButton)) {
        oldForm.remove();
    } else {
        keyInput?.closest("label")?.remove();
        keyInput?.remove();
        connectButton?.remove();
    }

    async function fileRequest(path, options = {}) {
        const response = await fetch(path, {
            ...options,
            credentials: "same-origin",
            headers: {
                "Content-Type": "application/json",
                ...(options.headers || {})
            }
        });

        if (!response.ok) {
            const detail = await response.text();
            if (response.status === 401) {
                window.cedarAuthenticated = false;
            }
            throw new Error("HTTP " + response.status + ": " + detail);
        }

        return response.json();
    }

    function makeText(className, value) {
        const element = document.createElement("div");
        element.className = className;
        element.textContent = value;
        return element;
    }

    async function refresh() {
        if (!window.cedarAuthenticated) {
            status.textContent = "Login required. Authenticate through Cedar first.";
            list.replaceChildren(
                makeText("memory-empty", "Your Cedar session is not authenticated.")
            );
            return;
        }

        try {
            const result = await fileRequest("/tools/files/pending");
            list.replaceChildren();

            if (!result.items.length) {
                list.appendChild(
                    makeText("memory-empty", "No pending workspace approvals.")
                );
            }

            for (const item of result.items) {
                const card = document.createElement("div");
                card.className = "file-approval-item";

                card.appendChild(makeText("memory-content", item.path));
                card.appendChild(makeText(
                    "memory-category",
                    item.bytes + " bytes - expires in " +
                    item.expires_in_seconds + " seconds"
                ));

                card.appendChild(makeText("file-preview", item.preview));

                const actions = document.createElement("div");
                actions.className = "memory-actions";

                const approve = document.createElement("button");
                approve.className = "memory-action approve";
                approve.textContent = "Approve write";

                const reject = document.createElement("button");
                reject.className = "memory-action reject";
                reject.textContent = "Reject";

                approve.addEventListener("click", async () => {
                    approve.disabled = true;
                    reject.disabled = true;

                    try {
                        await fileRequest("/tools/files/approve-write", {
                            method: "POST",
                            body: JSON.stringify({
                                approval_token: item.approval_token
                            })
                        });

                        status.textContent = "Approved and written: " + item.path;
                        await refresh();
                    } catch (error) {
                        status.textContent = "Approval failed: " + error.message;
                        approve.disabled = false;
                        reject.disabled = false;
                    }
                });

                reject.addEventListener("click", async () => {
                    approve.disabled = true;
                    reject.disabled = true;

                    try {
                        await fileRequest("/tools/files/reject-write", {
                            method: "POST",
                            body: JSON.stringify({
                                approval_token: item.approval_token
                            })
                        });

                        status.textContent = "Rejected: " + item.path;
                        await refresh();
                    } catch (error) {
                        status.textContent = "Rejection failed: " + error.message;
                        approve.disabled = false;
                        reject.disabled = false;
                    }
                });

                actions.append(approve, reject);
                card.appendChild(actions);
                list.appendChild(card);
            }

            status.textContent = result.items.length +
                " pending workspace approval(s).";
        } catch (error) {
            status.textContent = "Workspace approvals: " + error.message;
        }
    }

    // Keep logout available, but do not create a second login interface.
    let logoutButton = document.getElementById("cedarLogout");

    if (!logoutButton) {
        logoutButton = document.createElement("button");
        logoutButton.id = "cedarLogout";
        logoutButton.className = "memory-action reject";
        logoutButton.textContent = "Log out";
        refreshButton.insertAdjacentElement("afterend", logoutButton);
    }

    logoutButton.addEventListener("click", async () => {
        logoutButton.disabled = true;

        try {
            const response = await fetch("/auth/logout", {
                method: "POST",
                credentials: "same-origin"
            });

            if (!response.ok) throw new Error("Logout failed.");

            window.cedarAuthenticated = false;
            status.textContent = "Logged out.";
            list.replaceChildren(makeText("memory-empty", "Login required."));
            window.dispatchEvent(new Event("cedar-logged-out"));
        } catch (error) {
            status.textContent = error.message;
        } finally {
            logoutButton.disabled = false;
        }
    });

    refreshButton.addEventListener("click", refresh);

    if (window.cedarAuthReady) {
        window.cedarAuthReady.then(authenticated => {
            window.cedarAuthenticated = !!authenticated;
            refresh();
        });
    } else {
        refresh();
    }

    window.addEventListener("cedar-authenticated", refresh);
})();

// Cedar desktop approvals: uses the same session API key as file approvals.
(() => {
    const refreshButton = document.getElementById("desktopRefresh");
    const status = document.getElementById("desktopStatus");
    const list = document.getElementById("desktopPendingList");
    if (!refreshButton || !status || !list) return;


    async function request(path, options = {}) {

        const response = await fetch(path, {
            ...options,
            credentials: "same-origin",
            headers: {
                "Content-Type": "application/json",
                ...(options.headers || {})
            }
        });

        if (!response.ok) {
            throw new Error("HTTP " + response.status + ": " + await response.text());
        }
        return response.json();
    }

    function textNode(className, value) {
        const node = document.createElement("div");
        node.className = className;
        node.textContent = value;
        return node;
    }

    async function refresh() {
        try {
            const result = await request("/automation/desktop/pending");
            list.replaceChildren();

            if (!result.items.length) {
                list.appendChild(textNode("memory-empty", "No pending desktop actions."));
            }

            for (const item of result.items) {
                const card = document.createElement("div");
                card.className = "memory-item";

                const label = item.label ||
                    (item.app.toUpperCase() + (item.url ? " -> " + item.url : ""));
                card.appendChild(textNode("memory-content", label));
                card.appendChild(textNode(
                    "memory-category",
                    "Expires in " + item.expires_in_seconds + " seconds"
                ));

                const actions = document.createElement("div");
                actions.className = "memory-actions";

                const approve = document.createElement("button");
                approve.className = "memory-action approve";
                approve.textContent = "Approve";

                const reject = document.createElement("button");
                reject.className = "memory-action reject";
                reject.textContent = "Reject";

                approve.addEventListener("click", async () => {
                    approve.disabled = true;
                    reject.disabled = true;
                    try {
                        const result = await request(
                            "/automation/desktop/" + encodeURIComponent(item.id) + "/approve",
                            { method: "POST", body: "{}" }
                        );
                        status.textContent =
                            "Launch result: " + result.status +
                            (result.pid ? " (PID " + result.pid + ")" : "");
                        await refresh();
                    } catch (error) {
                        status.textContent = "Launch failed: " + error.message;
                        approve.disabled = false;
                        reject.disabled = false;
                    }
                });

                reject.addEventListener("click", async () => {
                    approve.disabled = true;
                    reject.disabled = true;
                    try {
                        await request(
                            "/automation/desktop/" + encodeURIComponent(item.id) + "/reject",
                            { method: "POST", body: "{}" }
                        );
                        status.textContent = "Desktop action rejected.";
                        await refresh();
                    } catch (error) {
                        status.textContent = "Rejection failed: " + error.message;
                        approve.disabled = false;
                        reject.disabled = false;
                    }
                });

                actions.append(approve, reject);
                card.appendChild(actions);
                list.appendChild(card);
            }

            if (result.items.length) {
                status.textContent = result.items.length + " pending desktop action(s).";
            }
        } catch (error) {
            status.textContent = "Desktop automation: " + error.message;
        }
    }


    const logoutButton = document.createElement("button");
    logoutButton.id = "cedarLogout";
    logoutButton.className = "memory-action reject";
    logoutButton.textContent = "Log out";
    logoutButton.style.marginTop = "8px";
    logoutButton.remove(); // Workspace panel owns the logout control.

    logoutButton.addEventListener("click", async () => {
        try {
            await fetch("/auth/logout", {
                method: "POST",
                credentials: "same-origin"
            });
            window.cedarAuthenticated = false;
            status.textContent = "Logged out. Connect again to use approvals.";
            list.replaceChildren(makeText("memory-empty", "Login required."));
            window.dispatchEvent(new Event("cedar-logged-out"));
        } catch (error) {
            status.textContent = "Logout failed: " + error.message;
        }
    });
    refreshButton.addEventListener("click", refresh);

    // Refresh pending desktop approvals while the dashboard is open.
    if (window.cedarAuthReady) window.cedarAuthReady.then(authenticated => { if (authenticated) refresh(); });

    setInterval(() => {
        if (window.cedarAuthenticated &&
            !document.hidden) {
            refresh();
        }
    }, 5000);
})();




// CEDAR_CENTRAL_SESSION_LOGIN
(() => {
    const topbar = document.querySelector(".topbar");
    if (!topbar || document.getElementById("cedarCentralLogin")) return;

    const panel = document.createElement("div");
    panel.id = "cedarCentralLogin";
    panel.style.cssText =
        "display:flex;align-items:center;gap:8px;margin-left:auto;flex-wrap:wrap;";

    const input = document.createElement("input");
    input.type = "password";
    input.autocomplete = "current-password";
    input.placeholder = "Cedar API key";
    input.setAttribute("aria-label", "Cedar API key");
    input.style.cssText =
        "width:145px;padding:9px 10px;border-radius:8px;" +
        "border:1px solid #444;background:#202027;color:white;";

    const button = document.createElement("button");
    button.type = "button";
    button.textContent = "Sign in";
    button.style.cssText =
        "padding:9px 14px;border-radius:8px;border:0;" +
        "background:#7957d5;color:white;cursor:pointer;";

    const state = document.createElement("span");
    state.style.cssText = "font-size:12px;color:#aaa;";
    state.textContent = "Checking session...";

    panel.append(input, button, state);
    topbar.appendChild(panel);

    function update(authenticated) {
        window.cedarAuthenticated = !!authenticated;
        input.hidden = !!authenticated;
        button.hidden = !!authenticated;
        state.textContent = authenticated ? "Authenticated" : "Not signed in";
        state.style.color = authenticated ? "#55c99a" : "#aaa";
    }

    async function checkSession() {
        try {
            const response = await fetch("/auth/status", {
                credentials: "same-origin"
            });
            if (!response.ok) throw new Error("Session check failed");
            const result = await response.json();
            update(result.authenticated);
        } catch {
            update(false);
            state.textContent = "API unavailable";
        }
    }

    async function login() {
        const key = input.value.trim();
        if (!key) {
            state.textContent = "Enter your API key.";
            return;
        }

        button.disabled = true;
        state.textContent = "Signing in...";

        try {
            const response = await fetch("/auth/login", {
                method: "POST",
                credentials: "same-origin",
                headers: {"Content-Type": "application/json"},
                body: JSON.stringify({api_key: key})
            });

            if (!response.ok) throw new Error("Invalid API key.");

            const result = await response.json();
            if (!result.authenticated) throw new Error("Authentication failed.");

            input.value = "";
            update(true);
            window.dispatchEvent(new Event("cedar-authenticated"));
        } catch (error) {
            input.value = "";
            update(false);
            state.textContent = error.message;
        } finally {
            button.disabled = false;
        }
    }

    button.addEventListener("click", login);
    input.addEventListener("keydown", event => {
        if (event.key === "Enter") login();
    });

    window.addEventListener("cedar-logged-out", () => update(false));

    if (window.cedarAuthReady) {
        window.cedarAuthReady.then(update).catch(() => update(false));
    } else {
        checkSession();
    }
})();

// Cedar browser approvals.
(() => {
    const desktopPanel = document.getElementById("desktopAutomationPanel");
    if (!desktopPanel || document.getElementById("browserAutomationPanel")) return;

    const panel = document.createElement("section");
    panel.id = "browserAutomationPanel";
    panel.className = "approval-section";

    const heading = document.createElement("div");
    heading.className = "section-heading";

    const icon = document.createElement("div");
    icon.className = "section-icon";

    const headingText = document.createElement("div");
    const title = document.createElement("h3");
    title.textContent = "Browser automation";

    const subtitle = document.createElement("p");
    subtitle.textContent = "Navigate, search and interact using visible Chromium";

    headingText.append(title, subtitle);
    heading.append(icon, headingText);

    const info = document.createElement("div");
    info.className = "approval-info";
    info.textContent =
        "Browser tasks require approval. Sensitive login, banking and checkout pages remain blocked.";

    const refreshButton = document.createElement("button");
    refreshButton.className = "refresh-button";
    refreshButton.textContent = "Refresh browser requests";

    const status = document.createElement("div");
    status.className = "approval-status";
    status.textContent = "Waiting for browser requests.";

    const list = document.createElement("div");
    list.className = "approval-list";

    panel.append(heading, info, refreshButton, status, list);
    desktopPanel.insertAdjacentElement("afterend", panel);

    function makeText(className, value) {
        const node = document.createElement("div");
        node.className = className;
        node.textContent = String(value || "");
        return node;
    }

    async function request(path, options = {}) {
        const response = await fetch(path, {
            credentials: "same-origin",
            ...options,
            headers: {
                "Content-Type": "application/json",
                ...(options.headers || {})
            }
        });

        const data = await response.json().catch(() => ({}));

        if (!response.ok) {
            throw new Error(data.detail || ("HTTP " + response.status));
        }

        return data;
    }

    async function refresh() {
        if (!window.cedarAuthenticated) {
            status.textContent = "Sign in to view browser approvals.";
            list.replaceChildren(
                makeText("memory-empty", "Authentication required.")
            );
            return;
        }

        try {
            const result = await request("/automation/browser/pending");
            list.replaceChildren();

            for (const item of result.items || []) {
                const card = document.createElement("div");
                card.className = "memory-item";

                card.appendChild(makeText(
                    "memory-content",
                    item.operation.toUpperCase() + ": " + item.url
                ));

                card.appendChild(makeText(
                    "memory-category",
                    "Expires in " + item.expires_in_seconds + " seconds"
                ));

                const actions = document.createElement("div");
                actions.className = "memory-actions";

                const approve = document.createElement("button");
                approve.className = "memory-action approve";
                approve.textContent = "Approve and open";

                const reject = document.createElement("button");
                reject.className = "memory-action reject";
                reject.textContent = "Reject";

                approve.addEventListener("click", async () => {
                    approve.disabled = true;
                    reject.disabled = true;

                    try {
                        const output = await request(
                            "/automation/browser/" +
                            encodeURIComponent(item.id) + "/approve",
                            { method: "POST", body: "{}" }
                        );

                        status.textContent =
                            "Browser started: " + output.status;

                        if (output.text || output.path || output.job_id) {
                            const resultNode = document.createElement("pre");
                            resultNode.className = "memory-content";
                            resultNode.style.whiteSpace = "pre-wrap";
                            resultNode.style.maxHeight = "240px";
                            resultNode.style.overflowY = "auto";
                            resultNode.textContent =
                                output.text || (output.job_id ? "Visible Chromium is running. Close its window when finished. Job: " + output.job_id : "Screenshot saved: " + output.path);
                            card.appendChild(resultNode);
                        }

                        await refresh();
                    } catch (error) {
                        status.textContent = "Browser action failed: " + error.message;
                        approve.disabled = false;
                        reject.disabled = false;
                    }
                });

                reject.addEventListener("click", async () => {
                    approve.disabled = true;
                    reject.disabled = true;

                    try {
                        await request(
                            "/automation/browser/" +
                            encodeURIComponent(item.id) + "/reject",
                            { method: "POST", body: "{}" }
                        );

                        status.textContent = "Browser request rejected.";
                        await refresh();
                    } catch (error) {
                        status.textContent = "Rejection failed: " + error.message;
                        approve.disabled = false;
                        reject.disabled = false;
                    }
                });

                actions.append(approve, reject);
                card.appendChild(actions);
                list.appendChild(card);
            }

            if (!result.items || !result.items.length) {
                list.appendChild(
                    makeText("memory-empty", "No pending browser actions.")
                );
            }

            status.textContent =
                (result.items || []).length + " pending browser action(s).";

        } catch (error) {
            status.textContent = "Browser automation: " + error.message;
        }
    }

    refreshButton.addEventListener("click", refresh);

    if (window.cedarAuthReady) {
        window.cedarAuthReady.then(authenticated => {
            if (authenticated) refresh();
        });
    }

    window.addEventListener("cedar-authenticated", refresh);

    setInterval(() => {
        if (window.cedarAuthenticated && !document.hidden) refresh();
    }, 5000);
})();

