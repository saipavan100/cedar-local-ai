/* Local Windows speech is always initiated by a click. Never submit the draft. */
(() => {
    const bar = document.createElement("div");
    bar.className = "cedar-voice";
    bar.setAttribute("role", "group");
    bar.setAttribute("aria-label", "Offline voice");
    const status = document.createElement("span");
    status.setAttribute("role", "status");
    const button = (label, task) => {
        const control = document.createElement("button");
        control.type = "button";
        control.textContent = label;
        control.addEventListener("click", task);
        bar.append(control);
        return control;
    };
    const dictate = button("Dictate", () => start("dictate"));
    const read = button("Read reply", () => start("speak"));
    const stop = button("Stop voice", cancel);
    stop.hidden = true;
    bar.append(status);
    document.querySelector(".composer").before(bar);
    status.textContent = "Offline English dictation adds to your draft.";
    let current = null;

    function request(operation, body) {
        return apiRequest("/settings/voice/" + operation, {
            method: "POST", body: JSON.stringify(body), keepalive: operation === "stop",
            headers: {"X-Cedar-Voice": "1"}
        });
    }
    function cancel() {
        if (!current || current.cancelled) return;
        current.cancelled = true;
        stop.disabled = true;
        status.textContent = "Stopping voice...";
        request("stop", {id: current.id}).catch(() => {
            if (current?.cancelled) status.textContent = "Stop unavailable. Waiting for the voice timeout.";
        });
    }
    async function start(operation) {
        if (current) return;
        if (busy) {
            status.textContent = "Wait for Cedar to finish the current reply.";
            return;
        }
        const speaking = operation === "speak";
        const payload = {id: crypto.randomUUID()};
        let shortened = false;
        if (speaking) {
            const replies = messages.querySelectorAll(".assistant .message-content");
            const text = replies[replies.length - 1]?.innerText.trim();
            if (!text) {
                status.textContent = "No reply to read in this conversation.";
                return;
            }
            shortened = text.length > 600;
            payload.text = text.slice(0, 600).replace(/[\uD800-\uDBFF]$/, "");
        }
        const draft = promptBox.value;
        const chat = activeConversationId;
        current = {id: payload.id, cancelled: false};
        dictate.disabled = read.disabled = true;
        stop.hidden = stop.disabled = false;
        bar.classList.add("active");
        status.textContent = speaking
            ? (shortened ? "Reading the first 600 characters." : "Reading the last reply.")
            : "Starting microphone. Speak one short phrase after a moment.";
        try {
            const response = await request(operation, payload);
            if (current.cancelled) return;
            if (speaking) {
                status.textContent = shortened ? "Finished the first 600 characters." : "Finished reading.";
            } else if (chat !== activeConversationId || busy || promptBox.value !== draft) {
                status.textContent = "Chat or draft changed. Dictation discarded.";
            } else {
                promptBox.value = draft + (draft && !/\s$/.test(draft) ? " " : "") + response.text;
                promptBox.dispatchEvent(new Event("input", {bubbles: true}));
                promptBox.focus();
                status.textContent = "Review your draft before sending.";
            }
        } catch (error) {
            status.textContent = error.message;
        } finally {
            if (current.cancelled) status.textContent = "Voice stopped.";
            current = null;
            stop.hidden = true;
            dictate.disabled = read.disabled = false;
            bar.classList.remove("active");
        }
    }
    window.addEventListener("pagehide", cancel);
    newChatButton.addEventListener("click", cancel);
    conversationList.addEventListener("click", cancel, true);
})();
