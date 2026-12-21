const byId = id => document.getElementById(id);
let ready = false;
let webMode = false;
let terminalMode = false;
byId("terminalMode").onclick = () => {
    const enabled = !terminalMode;
    setWebMode(false);
    terminalMode = enabled;
    byId("terminalMode").setAttribute("aria-pressed",String(enabled));
    byId("terminalOptions").hidden = !enabled;
    if (enabled) {
        byId("webHint").textContent = "Review commands before running. Keep credentials out of chat.";
        byId("prompt").placeholder = "Describe a task or use /run git status";
    }
};
function setWebMode(enabled) {
    webMode = enabled;
    terminalMode = false;
    byId("terminalMode").setAttribute("aria-pressed","false");
    byId("terminalOptions").hidden = true;
    byId("webMode").setAttribute("aria-pressed",String(enabled));
    byId("webHint").textContent = enabled ? "Separate window for this chat. Clicks and fills need review." : "Use Browser to interact with a page.";
    byId("prompt").placeholder = enabled ? 'Search for "Python docs" and open the first result' : "Message Cedar";
}
byId("webMode").onclick = () => {setWebMode(!webMode); byId("prompt").focus();};
const theme = byId("theme");
function applyTheme(dark) {
    document.documentElement.dataset.theme = dark ? "dark" : "light";
    theme.textContent = dark ? "Light mode" : "Dark mode";
}
applyTheme(localStorage.getItem("cedarTheme") !== "light");
theme.onclick = () => {
    applyTheme(document.documentElement.dataset.theme !== "dark");
    localStorage.setItem("cedarTheme", document.documentElement.dataset.theme);
};
const pendingDeletes = new Set();
const deleting = new Set();
let deleteTimer;
let listRequest = 0;
const filter = byId("filter");
function filterChats() {
    for (const row of conversationList.children)
        row.hidden = !row.firstChild.textContent.toLowerCase().includes(filter.value.trim().toLowerCase());
}
filter.oninput = filterChats;
function removeChat(item, row) {
    if (busy && activeConversationId === item.id) return;
    pendingDeletes.add(item.id);
    row.remove();
    if (activeConversationId === item.id) {
        const draft = promptBox.value;
        newChatButton.click();
        promptBox.value = draft;
    }
    const count = pendingDeletes.size;
    byId("undoText").textContent = count === 1 ? "Chat removed" : count + " chats removed";
    byId("undoDelete").textContent = count === 1 ? "Undo" : "Undo all";
    byId("undoBar").hidden = false;
    clearTimeout(deleteTimer);
    deleteTimer = setTimeout(commitDeletes, 6000);
}

byId("undoDelete").onclick = () => {
    clearTimeout(deleteTimer);
    pendingDeletes.clear();
    byId("undoBar").hidden = true;
    refreshConversationList().catch(error => showError(error.message));
};

async function commitDeletes() {
    clearTimeout(deleteTimer);
    if (!pendingDeletes.size) return;
    const batch = [...pendingDeletes];
    pendingDeletes.clear();
    byId("undoBar").hidden = true;
    const results = await Promise.allSettled(batch.map(async id => {
        deleting.add(id);
        try {
            await apiRequest("/conversations/" + encodeURIComponent(id), {method:"DELETE", keepalive:true});
        } finally {
            deleting.delete(id);
        }
    }));
    if (results.some(r => r.status === "rejected")) {
        byId("notice").textContent = "Some chats could not be deleted. Check Recent chats.";
        byId("notice").hidden = false;
    }
    await Promise.allSettled([refreshConversationList(), refreshMemoryPanel()]);
}
window.addEventListener("pagehide", commitDeletes);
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
        label.textContent = "CEDAR";
        wrapper.appendChild(label);
    }

    const body = document.createElement("div");
    body.className = "message-content";
    if (role === "assistant") renderAnswer(body,content);
    else body.textContent = content;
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
        const data = await response.json().catch(() => ({}));
        if (response.status === 401 && !byId("login").open) byId("login").showModal();
        throw new Error(data.detail || "Request failed");
    }

    return response.json();
}

async function refreshConversationList() {
    if (!conversationList) return;

    const request = ++listRequest;
    const items = await apiRequest("/conversations");
    if (request !== listRequest) return;
    conversationList.replaceChildren();

    for (const item of items) {
        if (pendingDeletes.has(item.id) || deleting.has(item.id)) continue;
        const button = document.createElement("button");
        button.className = "conversation-item";
        button.textContent = item.title || "New conversation";
        button.title = `${item.message_count} messages`;
        button.classList.toggle(
            "active",
            item.id === activeConversationId
        );

        button.addEventListener("click", () => openConversation(item.id));
        const row = document.createElement("div");
        row.className = "chat-row";
        const remove = document.createElement("button");
        remove.className = "delete";
        remove.title = "Delete chat";
        remove.setAttribute("aria-label", "Delete " + item.title);
        remove.innerHTML = '<svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="1.7" aria-hidden="true"><path d="M3 6h18M9 6V3h6v3M6 6l1 15h10l1-15M10 10v7m4-7v7"/></svg>';
        remove.onclick = () => removeChat(item, row);
        row.append(button,remove);
        conversationList.appendChild(row);
    }
    filterChats();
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

        document.body.classList.remove("expanded");
        setWebMode(false);
        if (pendingDeletes.has(id) || deleting.has(id)) return;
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

const stopButton = byId("stop");
let activeJob;
async function stopCurrent() {
    const job = activeJob;
    if (!job || job.stopping) return;
    job.stopping = true;
    stopButton.disabled = true;
    job.element.textContent = "Stopping...";
    if (!job.url) return;
    try {
        const stopped = await apiRequest(job.url + "/stop", {method:"POST"});
        if (stopped.paths?.length) job.paths = stopped.paths;
        job.controller.abort();
    } catch (error) {
        if (activeJob !== job) return;
        job.stopping = false;
        stopButton.disabled = false;
        job.element.textContent = "Could not confirm Stop. Retry.";
    }
}
stopButton.onclick = stopCurrent;
document.addEventListener("keydown", event => {
    if (event.key === "Escape" && busy && !document.querySelector("dialog[open]")) stopCurrent();
});

function showStopped(job) {
    if (job.paths?.length) {
        renderFiles(job.element, "Stopped early. Partial results from this search.",job.paths);
    } else {
        job.element.textContent = "Stop requested. Actions already started may finish.";
    }
}

async function sendMessage(text) {
    if (busy || !text.trim()) return;
    if (!ready && !text.startsWith("/run ") && !/\b(?:pods?|nodes?|minikube|docker|cli tools|running|stopped|started|ready|status|(?:start|stop|restart) (?:it|that|this|cluster))\b/i.test(text) && (webMode || !/\bfiles?\b/i.test(text))) { byId("notice").hidden = false; return; }

    closeModels();
    busy = true;
    document.body.classList.add("sending");
    window.crewEffect?.("send");
    promptBox.value = "";
    promptBox.style.height = "auto";
    byId("terminalMode").disabled = true;
    byId("webMode").disabled = true;
    sendButton.disabled = true;
    byId("model").disabled = byId("modeSelect").disabled = true;

    addMessage("user", text);
    const responseElement = addMessage("assistant", "Thinking...");
    const roleLabel = responseElement.previousElementSibling;
    const job = {id:Array.from(crypto.getRandomValues(new Uint8Array(16)), b => b.toString(16).padStart(2,"0")).join(""), element:responseElement, controller:new AbortController(),
                 started:Date.now(), stopping:false, status:"Starting"};
    activeJob = job;
    responseElement.classList.add("working");
    sendButton.hidden = true;
    stopButton.hidden = false;
    stopButton.disabled = false;
    const timer = setInterval(async () => {
        if (job.stopping || activeJob !== job) return;
        const elapsed = Math.floor((Date.now()-job.started)/1000);
        const timerLabel = job.status + "  (" + elapsed + "s)";
        const current = responseElement.querySelector(".result-meta");
        if (current) current.textContent = timerLabel;
        else responseElement.textContent = timerLabel;
        if (!job.url || job.polling) return;
        job.polling = true;
        try {
            const state = await apiRequest(job.url);
            if (activeJob !== job || job.stopping) return;
            if (state.progress) job.status = state.progress;
            if (state.paths?.length && state.paths.length !== job.paths?.length) {
                job.paths = state.paths;
                renderFiles(responseElement,job.status,job.paths);
                responseElement.parentElement.scrollIntoView({block:"start"});
            }
        } catch { /* Keep the elapsed time if a progress poll fails. */ }
        finally { job.polling=false; }
    },1000);

    try {
        if (!activeConversationId) {
            await createConversation();
        }

        if (job.stopping) { responseElement.textContent = "Stopped."; return; }
        job.url = "/conversations/" + encodeURIComponent(activeConversationId) + "/requests/" + job.id;
        const data = await apiRequest(
            `/conversations/${encodeURIComponent(activeConversationId)}/messages`,
            {
                method: "POST",
                signal:job.controller.signal,
                body: JSON.stringify({ content: text, browser: webMode, shell:terminalMode ? byId("shell").value : null, folder:terminalMode ? byId("workdir").value.trim() : "", request_id:job.id })
            }
        );

        clearInterval(timer);
        stopButton.hidden = true;
        activeJob = null;
        if (data.stopped) { showStopped(job); return; }
        renderAnswer(responseElement,data.response || "(Empty response)");
        responseElement.parentElement.scrollIntoView({block:"start"});
        if (roleLabel) roleLabel.textContent = "Cedar  /  " + data.model;
        if (data.steps?.some(step => step.tool === "browser")) setWebMode(true);
        if (window.cedarRenderSteps) window.cedarRenderSteps(responseElement.parentElement, data.steps);
        conversationTitle.textContent =
            conversationTitle.textContent === "New conversation"
                ? text.slice(0, 50)
                : conversationTitle.textContent;

        await refreshConversationList();
    } catch (error) {
        if (error.name === "AbortError") {
            showStopped(job);
            return;
        }
        if (roleLabel) roleLabel.textContent = "REQUEST ERROR";
        responseElement.textContent = error.message;
        if (!promptBox.value) promptBox.value = text;
    } finally {
        clearInterval(timer);
        responseElement.classList.remove("working");
        activeJob = null;
        stopButton.hidden = true;
        sendButton.hidden = false;
        busy = false;
        document.body.classList.remove("sending");
        updateMemoryControls();
        refreshMemoryPanel();
        byId("terminalMode").disabled = false;
        byId("webMode").disabled = false;
        sendButton.disabled = false;
        byId("model").disabled = byId("modeSelect").disabled = false;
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

    setWebMode(false);
    activeConversationId = null;
    document.body.classList.remove("expanded");
    messages.replaceChildren();
    welcome.hidden = false;
    promptBox.value = "";
    conversationTitle.textContent = "New conversation";
    refreshConversationList().catch(error => showError(error.message));
    promptBox.focus();
});

document.querySelectorAll(".suggestion").forEach(button => {
    button.addEventListener("click", () => {
        promptBox.value = button.dataset.prompt;
        promptBox.focus();
    });
});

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
    } else {
        const forget = document.createElement("button");
        forget.textContent = "Forget";
        forget.onclick = async () => {
            if (!confirm("Remove this saved fact? Existing chats and summaries will remain.")) return;
            try {
                await apiRequest("/memory/facts/" + item.id, {method:"DELETE"});
                await refreshMemoryPanel();
            } catch (e) { memoryStatus.textContent = e.message; }
        };
        card.appendChild(forget);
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
        memoryStatus.textContent = "Reading this conversation (this can take a few minutes on CPU)...";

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

// Cedar approvals and mode (one queue for every action).
// Model-generated text is always rendered with textContent.
(() => {
    const list = document.getElementById("approvalList");
    const status = document.getElementById("approvalStatus");
    const modeSelect = document.getElementById("modeSelect");
    const footerTitle = document.getElementById("modeFooterTitle");
    const footerText = document.getElementById("modeFooterText");

    const MODE_TEXT = {
        manual: ["Manual mode", "Every action waits for your approval."],
        auto: ["Auto mode", "Routine checks run automatically. Other commands and system changes need review."],
        plan: ["Plan mode", "Cedar reads and plans; nothing is changed."]
    };

    async function call(path, options = {}) {
        const response = await fetch(path, {
            credentials: "same-origin",
            ...options,
            headers: {"Content-Type": "application/json", ...(options.headers || {})}
        });
        const data = await response.json().catch(() => ({}));
        if (!response.ok) throw new Error(data.detail || `Error ${response.status}`);
        return data;
    }

    function el(tag, className, text) {
        const node = document.createElement(tag);
        if (className) node.className = className;
        if (text !== undefined) node.textContent = text;
        return node;
    }

    function showMode(mode) {
        modeSelect.value = mode;
        const [title, text] = MODE_TEXT[mode] || MODE_TEXT.manual;
        footerTitle.textContent = title;
        footerText.textContent = text;
        document.body.dataset.mode = mode;
    }

    function setApprovalState(id, state, message, data = {}) {
        const cards = document.querySelectorAll(".approval-card");
        for (const card of cards) {
            if (card.dataset.approvalId !== String(id)) continue;
            card.dataset.approvalState = state;
            const resultBox=card.querySelector(".approval-result");
            const text = card.closest(".message")?.querySelector(".message-content");
            if (card.dataset.kind === "terminal" && text && state !== "pending") {
                text.textContent = state === "deciding" ? "Processing your decision…" : message;
                if (state !== "deciding") {
                    const details = el("details", "step-line");
                    const title = data.next_action ? "Previous attempt" :
                        state === "done" ? "Command details" :
                        state === "failed" ? "Diagnostic details" : "Request details";
                    details.appendChild(el("summary","",title));
                    const log = [card.dataset.approvalLabel,
                        ...(data.attempts || []).map(a => a.command + "\n" + a.output),
                        data.final_command, data.output || (state === "failed" ? message : "")
                    ].filter(Boolean).join("\n\n");
                    details.appendChild(el("pre", "", log));
                    card.replaceWith(details);
                    continue;
                }
            }
            if (/^https:\/\/easychair\.org\/publications\/paper\/[\w-]+$/m.test(message)) {
                renderAnswer(resultBox,message);
            } else resultBox.textContent = message;

            if (state !== "pending" && state !== "deciding") {
                const bubble = card.closest(".message");
                const response = bubble && bubble.querySelector(".message-content");
                if (response) {
                    const waiting = `Waiting for your approval: ${card.dataset.approvalLabel}`;
                    const status = state === "failed" ? "Action incomplete" : state === "done" ? "Approved and completed"
                        : state === "rejected" ? "Approval rejected"
                        : "No longer pending";
                    response.textContent = response.textContent.replace(
                        waiting, `${status}: ${card.dataset.approvalLabel}`
                    );
                }
            }

            const actions = card.querySelector(".approval-actions");
            if (!actions) continue;
            if (state === "pending" || state === "deciding") {
                actions.querySelectorAll("button").forEach(button => {
                    button.disabled = state === "deciding";
                });
            } else {
                actions.remove();
            }
        }
    }

    // One card used both in the chat and in the side panel.
    function approvalCard(id, label, kind, onDecided) {
        const card = el("div", "memory-item approval-card");
        card.dataset.approvalId = String(id);
        card.dataset.kind = kind;
        card.dataset.approvalLabel = label;
        card.dataset.approvalState = "pending";
        card.appendChild(el("div", "memory-content", label));
        const result = el("div", "memory-category approval-result", "Waiting for your approval");
        card.appendChild(result);

        const actions = el("div", "memory-actions approval-actions");
        const approve = el("button", "memory-action approve", "Approve");
        const reject = el("button", "memory-action reject", "Reject");
        actions.append(approve, reject);
        card.appendChild(actions);
        async function decide(decision) {
            if (card.dataset.approvalState !== "pending") return;
            setApprovalState(id, "deciding", decision === "approve" ? "Approving..." : "Rejecting...");
            const stop = el("button","reject","Stop");
            let poll;
            if (decision==="approve" && ["browser","terminal","workflow"].includes(kind)) {
                poll=setInterval(async()=>{
                    try {
                        const state=await call("/approvals/"+encodeURIComponent(id)+"/progress");
                        if(state.progress && card.dataset.approvalState==="deciding") result.textContent=state.progress;
                    } catch { /* Keep the approval request active. */ }
                },1200);
                actions.appendChild(stop);
                stop.onclick = async () => {
                    await call("/approvals/" + encodeURIComponent(id) + "/stop",{method:"POST"});
                    stop.disabled = true;
                    stop.textContent = "Stopping";
                };
            }
            try {
                const data = await call(`/approvals/${encodeURIComponent(id)}/${decision}`,
                                        {method: "POST", body: "{}"});
                if(data.next_action?.action_id) {
                    for(const previous of document.querySelectorAll("#messages .approval-card")){
                        if(previous.dataset.approvalId===String(id)){
                            previous.after(approvalCard(data.next_action.action_id,data.next_action.label,data.next_action.kind));
                        }
                    }
                }
                setApprovalState(id, data.status === "failed" ? "failed" : data.status === "rejected" ? "rejected" : "done",
                                 data.status === "rejected" ? "Rejected" : (data.message || "Done"), data);
            } catch (error) {
                try {
                    const current = await call("/approvals");
                    const stillPending = current.items.some(item => String(item.id) === String(id));
                    if (stillPending) {
                        setApprovalState(id, "pending", "Decision failed: " + error.message);
                    } else {
                        setApprovalState(id, "closed", "Action could not be confirmed. " + error.message);
                    }
                } catch (_syncError) {
                    setApprovalState(id, "pending", "Decision failed: " + error.message);
                }
            } finally { clearInterval(poll); }
            await refresh();
            if (onDecided) onDecided();
        }

        approve.addEventListener("click", () => decide("approve"));
        reject.addEventListener("click", () => decide("reject"));
        return card;
    }

    async function refresh() {
        if (!window.cedarAuthenticated) {
            status.textContent = "Sign in to see pending actions.";
            list.replaceChildren();
            return;
        }
        try {
            const data = await call("/approvals");
            const pendingIds = new Set(data.items.map(item => String(item.id)));
            document.querySelectorAll(".approval-card").forEach(card => {
                if (card.dataset.approvalState === "pending" &&
                    !pendingIds.has(card.dataset.approvalId)) {
                    setApprovalState(card.dataset.approvalId, "closed",
                                     "No longer pending (expired or already decided).");
                }
            });
            if (!list.querySelector('[data-approval-state="deciding"]')) {
                list.replaceChildren(...data.items.map(item => approvalCard(item.id, item.label, item.kind)));
            }
            byId("settings").textContent = data.items.length ? "Settings (" + data.items.length + ")" : "Settings";
            status.textContent = data.items.length
                ? `${data.items.length} action(s) waiting.`
                : "No pending actions.";
        } catch (error) {
            status.textContent = error.message;
        }
    }

    // Called by sendMessage(): show what Cedar did, and approval buttons inline.
    window.cedarRenderSteps = function (bubble, steps) {
        if (!steps || !steps.length) return;
        if (steps.length===1 && steps[0].tool==="find_files" && !steps[0].result.error) return;
        const box = el("div", "step-list");
        for (const step of steps) {
            const r = step.result || {};
            if (r.status === "awaiting_approval") {
                box.appendChild(approvalCard(r.action_id, r.label, r.kind));
            } else {
                const detail = el("details","step-line");
                const title = r.error ? "Failed" : r.status === "planned" ? "Planned" : "Tool result";
                detail.appendChild(el("summary","",title + " / " + step.tool.replaceAll("_"," ")));
                detail.appendChild(el("pre","",JSON.stringify({arguments:step.args,result:r},null,2)));
                box.appendChild(detail);
            }
        }
        bubble.appendChild(box);
        refresh();
    };

    modeSelect.addEventListener("change", async () => {
        const wanted = modeSelect.value;
        if (wanted === "auto" && !confirm(
            "Auto runs supported local checks, launches apps, opens websites and searches without asking. " +
            "Other commands and system changes still need review.\n\nText it reads (emails, web pages) could " +
            "mislead the model. Use Auto only while you are watching.\n\nSwitch to Auto?")) {
            const current = await call("/settings/mode").catch(() => ({mode: "manual"}));
            showMode(current.mode);
            return;
        }
        try {
            showMode((await call("/settings/mode", {method: "POST", body: JSON.stringify({mode: wanted})})).mode);
        } catch (error) {
            const current = await call("/settings/mode").catch(() => ({mode: "manual"}));
            showMode(current.mode);
            alert("Could not change mode: " + error.message);
        }
    });

    window.addEventListener("cedar-authenticated", () =>
        call("/settings/mode").then(data => showMode(data.mode)).catch(() => showMode("manual")));
    window.addEventListener("cedar-authenticated", refresh);
    (window.cedarAuthReady || Promise.resolve()).then(refresh);
    setInterval(refresh, 5000);
})();

const modelButton = byId("model");
const modelOptions = byId("modelOptions");
function modelLabel(tag) {
    const [family, spec=""] = tag.split("/").pop().split(":");
    const size = spec.match(/(?:^|[-_])(\d+(?:\.\d+)?[bm])(?=$|[-_])/i);
    const name = family.replace(/([a-z])(\d)/gi,"$1 $2").replace(/[-_]+/g," ")
        .replace(/\b[a-z]/g,letter=>letter.toUpperCase());
    return [name || tag, size ? size[1].toUpperCase() : ""];
}
function closeModels(focus=false) {
    modelOptions.hidden=true;
    modelButton.setAttribute("aria-expanded","false");
    if (focus) modelButton.focus();
}
function displayModels(data) {
    const [name,size]=modelLabel(data.selected);
    byId("modelName").textContent=name;
    byId("modelSize").textContent=size;
    byId("modelSize").hidden=!size;
    modelButton.title=data.selected;
    modelButton.setAttribute("aria-label","Change local model, "+data.selected);
    modelOptions.replaceChildren(outputNode("div","model-heading","Installed models"));
    for (const tag of data.models) {
        const option=document.createElement("button");
        option.type="button";
        option.setAttribute("aria-pressed",String(tag===data.selected));
        option.append(outputNode("b","",modelLabel(tag).join(" ").trim()),outputNode("small","",tag));
        option.onclick=async()=>{
            closeModels(true);
            if (tag!==data.selected) {
                await loadModels(tag);
                if (!busy) modelButton.focus();
            }
        };
        modelOptions.append(option);
    }
}
modelButton.onclick=()=>{
    if (!modelOptions.hidden) return closeModels(true);
    if (!modelOptions.childElementCount) return loadModels();
    modelOptions.hidden=false;
    modelButton.setAttribute("aria-expanded","true");
    const left=modelButton.getBoundingClientRect().left;
    modelOptions.style.left=Math.max(10-left,Math.min(0,innerWidth-left-modelOptions.offsetWidth-10))+"px";
    modelOptions.querySelector('[aria-pressed="true"]')?.focus({preventScroll:true});
};
modelButton.parentElement.addEventListener("keydown",event=>{
    if(event.key==="Escape" && !modelOptions.hidden) {
        event.preventDefault();closeModels(true);return;
    }
    if(!["ArrowUp","ArrowDown","Home","End"].includes(event.key)) return;
    event.preventDefault();
    if(modelOptions.hidden) return modelButton.click();
    const all=[...modelOptions.querySelectorAll("button")];
    const i=all.indexOf(document.activeElement);
    const next=event.key==="Home"?0:event.key==="End"?all.length-1:i+(event.key==="ArrowUp"?-1:1);
    all[(next+all.length)%all.length]?.focus();
});
for (const type of ["pointerdown","focusin"]) document.addEventListener(type,event=>{
    if (!modelOptions.hidden && !modelButton.parentElement.contains(event.target)) closeModels();
});
window.addEventListener("resize",()=>closeModels());

async function loadModels(model) {
    if (busy) return;
    const picker = byId("model");
    const notice = byId("notice");
    closeModels();
    picker.disabled = true;
    ready = false;
    try {
        const data = await apiRequest("/settings/models", model ?
            {method:"POST", body:JSON.stringify({model})} : {});
        displayModels(data);
        byId("runtime").textContent = "Ollama connected";
        byId("route").textContent = data.tools ? "Chat and tools" : "Chat only";
        notice.hidden = data.tools;
        notice.textContent = data.tools ? "" : "This model supports chat only. Choose a tool model to run actions.";
        ready = true;
    } catch (error) {
        byId("runtime").textContent = "Model unavailable";
        byId("route").textContent = "";
        notice.hidden = false;
        notice.textContent = error.message + " Open Chats to refresh models.";
    } finally { picker.disabled = busy; }
}

function renderSkills(data) {
    byId("tools").textContent = data.tools.join(", ");
    byId("skills").replaceChildren(...data.skills.map(name => {
        const button = document.createElement("button");
        button.textContent = name;
        button.onclick = () => {
            promptBox.value = "/skill " + name + " " + promptBox.value;
            byId("drawer").close();
            promptBox.focus();
        };
        const row = document.createElement("div");
        row.className = "row";
        const remove = document.createElement("button");
        remove.textContent = "Remove";
        remove.onclick = async () => {
            if (!confirm("Remove skill " + name + "?")) return;
            try {
                renderSkills(await apiRequest("/settings/skills/" + encodeURIComponent(name), {method:"DELETE"}));
                byId("skillStatus").textContent = "Removed " + name;
            } catch (e) { byId("skillStatus").textContent = e.message; }
        };
        row.append(button, remove);
        return row;
    }));
}
byId("install").onsubmit = async event => {
    event.preventDefault();
    const file = byId("file").files[0];
    try {
        if (!file || file.size > 8192 || !/\.md$/i.test(file.name)) throw Error("Choose a Markdown file up to 8 KB.");
        const content = await file.text();
        const name = byId("skillName").value;
        renderSkills(await apiRequest("/settings/skills", {method:"POST",body:JSON.stringify({name,content})}));
        byId("skillStatus").textContent = "Installed " + name;
        byId("install").reset();
    } catch (error) { byId("skillStatus").textContent = error.message; }
};
byId("settings").onclick = () => {
    byId("drawer").showModal();
    apiRequest("/settings/skills").then(renderSkills).catch(e => byId("skillStatus").textContent = e.message);
};
byId("close").onclick = () => byId("drawer").close();
byId("refresh").onclick = () => loadModels();
byId("toggleHistory").onclick = () => document.body.classList.toggle("expanded");
byId("logout").onclick = async () => {
    await apiRequest("/auth/logout", {method:"POST"});
    location.reload();
};
byId("login").oncancel = e => e.preventDefault();
byId("signin").onsubmit = async event => {
    event.preventDefault();
    try {
        await apiRequest("/auth/login",{method:"POST",body:JSON.stringify({api_key:byId("key").value.trim()})});
        location.reload();
    } catch (e) { byId("loginError").textContent = e.message; }
};
apiRequest("/auth/status").then(data => {
    if (!data.authenticated) return byId("login").showModal();
    window.cedarAuthenticated = true;
    window.dispatchEvent(new Event("cedar-authenticated"));
    refreshConversationList().catch(e => showError(e.message));
    refreshMemoryPanel();
    loadModels();
}).catch(e => showError(e.message));

function renderTasks() {
    const tasks = JSON.parse(localStorage.getItem("cedarTasks") || "[]");
    byId("tasks").replaceChildren(...tasks.map((task, index) => {
        const row = document.createElement("div");
        row.className = "row";
        const use = document.createElement("button");
        use.textContent = task.name;
        use.onclick = () => {
            if (promptBox.value && !confirm("Replace the current draft?")) return;
            promptBox.value = task.prompt;
            promptBox.dispatchEvent(new Event("input"));
            byId("drawer").close();
            promptBox.focus();
        };
        const remove = document.createElement("button");
        remove.textContent = "Remove";
        remove.onclick = () => {
            if (!confirm("Remove this saved task?")) return;
            tasks.splice(index,1);
            localStorage.setItem("cedarTasks",JSON.stringify(tasks));
            renderTasks();
        };
        row.append(use,remove);
        return row;
    }));
}
byId("saveTask").onsubmit = event => {
    event.preventDefault();
    const tasks = JSON.parse(localStorage.getItem("cedarTasks") || "[]");
    const name = byId("taskName").value.trim();
    const prompt = byId("taskPrompt").value.trim();
    if (!name || !prompt || tasks.some(t => t.name === name)) {
        byId("taskStatus").textContent = "Enter a unique task name and a request.";
        return;
    }
    localStorage.setItem("cedarTasks",JSON.stringify([...tasks,{name,prompt}]));
    byId("saveTask").reset();
    byId("taskStatus").textContent = "Saved";
    renderTasks();
};
window.addEventListener("cedar-authenticated",renderTasks);
