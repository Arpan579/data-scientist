/**
 * app.js – Chat UI shell logic.
 * Handles:
 *   - Auth guard (redirect if not logged in)
 *   - Sidebar toggle (mobile responsive)
 *   - Logout
 *   - Textarea auto-resize
 *   - Placeholder chat message rendering (actual agent API comes in later chunks)
 */
 
// ── Auth Guard ─────────────────────────────────────────────
 
const accessToken = localStorage.getItem("access_token");
const userEmail   = localStorage.getItem("user_email");
 
if (!accessToken) {
    window.location.href = "/";
}
 
const userAvatarEl = document.getElementById("userAvatar");
const userEmailEl  = document.getElementById("userEmail");
 
let currentSessionId = null;
let sessionCache = new Map(); // UI memory optimization
let isGenerating = false;     // Mutex lock to prevent AI spam
 
if (userEmail) {
    userEmailEl.textContent = userEmail;
    userAvatarEl.textContent = userEmail.charAt(0).toUpperCase();
}
 
// ── Render Helper: PDF + Image markdown ───────────────────
 
/**
 * Pre-process markdown content before passing to marked.parse().
 * Converts PDF markdown images to clickable download buttons,
 * and keeps regular image markdown as-is for marked to handle.
 */
function preprocessContent(content) {
    // Convert ANY markdown PDF → styled download button
    content = content.replace(
        /!\[(.*?)\]\((.*?)\.pdf\)/gi,
        (match, label, url) => {
            return `<a href="${url}" download target="_blank" rel="noopener" style="
                display: inline-flex;
                align-items: center;
                gap: 8px;
                padding: 10px 18px;
                background: linear-gradient(135deg, #14438a, #1a6fc4);
                color: white;
                border-radius: 10px;
                text-decoration: none;
                font-weight: 600;
                font-size: 14px;
                margin-top: 8px;
                box-shadow: 0 4px 12px rgba(20,67,138,0.3);
                transition: opacity 0.2s;
            " onmouseover="this.style.opacity='0.85'" onmouseout="this.style.opacity='1'">
                📄 Download ${label || "PDF"}
            </a>`;
        }
    );

    return content;
}
// ── Sidebar Sessions ───────────────────────────────────────
 
async function loadSessions() {
    const chatHistoryDiv = document.getElementById("chatHistory");
    
    // 10. Shimmer loader on initial request
    if (chatHistoryDiv.children.length === 0) {
        chatHistoryDiv.innerHTML = `
            <div class="sidebar-shimmer"></div>
            <div class="sidebar-shimmer"></div>
            <div class="sidebar-shimmer"></div>
        `;
    }
 
    try {
        const res = await fetch("/api/chat/sessions", {
            headers: { "Authorization": `Bearer ${accessToken}` }
        });
        if (!res.ok) return;
        const data = await res.json();
        
        chatHistoryDiv.innerHTML = ""; // Clear existing
 
        if (!data.sessions || data.sessions.length === 0) {
            chatHistoryDiv.innerHTML = `<div class="chat-history-empty">No conversations yet.<br>Start a new chat!</div>`;
            return;
        }
 
        // 8. Grouping Logic
        const today = new Date();
        const yesterday = new Date();
        yesterday.setDate(today.getDate() - 1);
        
        const groups = { "Today": [], "Yesterday": [], "Previous 7 Days": [] };
        
        data.sessions.forEach(session => {
            const d = new Date(session.updated_at);
            if (d.toDateString() === today.toDateString()) groups["Today"].push(session);
            else if (d.toDateString() === yesterday.toDateString()) groups["Yesterday"].push(session);
            else groups["Previous 7 Days"].push(session);
        });
 
        Object.keys(groups).forEach(groupName => {
            const arr = groups[groupName];
            if (arr.length === 0) return;
            
            const header = document.createElement("div");
            header.className = "session-group-header";
            header.textContent = groupName;
            chatHistoryDiv.appendChild(header);
            
            arr.forEach(session => {
                const btn = document.createElement("div");
                btn.className = "session-item-container" + (currentSessionId === session.id ? " active-session" : "");
                
                // 6. Fix "New Chat" empty titles natively
                let displayTitle = session.title;
                if (displayTitle.trim() === "New Chat" && session.last_message) {
                    const words = session.last_message.split(" ");
                    displayTitle = words.slice(0, 5).join(" ") + (words.length > 5 ? "..." : "");
                    if (!session.last_message.trim()) displayTitle = "New Chat";
                }
                
                // 5. Error highlighting
                let previewText = session.last_message || "...";
                let previewClass = "session-preview";
                const lowerPrev = previewText.toLowerCase();
                if (lowerPrev.includes("error") || lowerPrev.includes("429") || lowerPrev.includes("failed")) {
                    previewClass += " error-preview";
                    previewText = "⚠️ " + previewText;
                }
                
                const bodyDiv = document.createElement("div");
                bodyDiv.style.flex = "1";
                bodyDiv.style.overflow = "hidden";
                bodyDiv.innerHTML = `
                    <div class="session-title">${escapeHtml(displayTitle)}</div>
                    <div class="${previewClass}">${escapeHtml(previewText)}</div>
                `;
                bodyDiv.addEventListener("click", () => selectSession(session.id));
                
                const actionsDiv = document.createElement("div");
                actionsDiv.className = "session-actions";
                
                const renameBtn = document.createElement("button");
                renameBtn.className = "action-icon-btn";
                renameBtn.textContent = "✏️";
                renameBtn.addEventListener("click", (e) => {
                    e.stopPropagation();
                    const newTitle = prompt("Enter new title:", displayTitle);
                    if (newTitle) renameSession(session.id, newTitle);
                });
                
                const delBtn = document.createElement("button");
                delBtn.className = "action-icon-btn";
                delBtn.textContent = "🗑️";
                delBtn.addEventListener("click", (e) => {
                    e.stopPropagation();
                    if (confirm("Are you sure you want to delete this chat?")) deleteSession(session.id);
                });
                
                actionsDiv.appendChild(renameBtn);
                actionsDiv.appendChild(delBtn);
                
                btn.appendChild(bodyDiv);
                btn.appendChild(actionsDiv);
                chatHistoryDiv.appendChild(btn);
            });
        });
        
    } catch (err) {
        console.error("Failed to load sessions:", err);
    }
}
 
async function renameSession(sessionId, newTitle) {
    try {
        await fetch(`/api/chat/sessions/${sessionId}`, {
            method: "PUT",
            headers: { "Content-Type": "application/json", "Authorization": `Bearer ${accessToken}` },
            body: JSON.stringify({ title: newTitle })
        });
        loadSessions(); // Re-render purely
    } catch (e) {
        console.error("Rename failed", e);
    }
}
 
async function deleteSession(sessionId) {
    try {
        await fetch(`/api/chat/sessions/${sessionId}`, {
            method: "DELETE",
            headers: { "Authorization": `Bearer ${accessToken}` }
        });
        sessionCache.delete(sessionId);
        if (currentSessionId === sessionId) {
            document.getElementById("newChatBtn").click(); // Hard clear UI safely
        } else {
            loadSessions();
        }
    } catch (e) {
        console.error("Delete failed", e);
    }
}
 
async function selectSession(sessionId) {
    if (isGenerating) return; // Prevent thread swap midway
    currentSessionId = sessionId;
    loadSessions(); // Re-render to highlight active
    closeSidebar();
    
    // Clear current board
    const messagesArea = document.getElementById("messagesArea");
    messagesArea.innerHTML = "";
    if (welcomeState) welcomeState.style.display = "none";
    
    // 1. Check UI Local Cache to skip API requests!
    if (sessionCache.has(sessionId)) {
        const history = sessionCache.get(sessionId);
        history.forEach(msg => addMessageSilent(msg.content, msg.role));
        return;
    }
    
    // 2. Fallback to API Fetch Memory
    try {
        const res = await fetch(`/api/chat/history?session_id=${sessionId}`, {
            headers: { "Authorization": `Bearer ${accessToken}` }
        });
        if (!res.ok) return;
        const data = await res.json();
        const history = data.history || [];
        sessionCache.set(sessionId, history); // Save natively
        history.forEach(msg => addMessageSilent(msg.content, msg.role));
    } catch (err) {
        console.error("Failed to load history:", err);
    }
}
 
// ── Sidebar Toggle ─────────────────────────────────────────
 
const sidebar        = document.getElementById("sidebar");
const sidebarOverlay = document.getElementById("sidebarOverlay");
const hamburgerBtn   = document.getElementById("hamburgerBtn");
 
function openSidebar() {
    sidebar.classList.add("open");
    sidebarOverlay.classList.add("active");
}
 
function closeSidebar() {
    sidebar.classList.remove("open");
    sidebarOverlay.classList.remove("active");
}
 
hamburgerBtn.addEventListener("click", openSidebar);
sidebarOverlay.addEventListener("click", closeSidebar);
 
// ── Logout ─────────────────────────────────────────────────
 
document.getElementById("logoutBtn").addEventListener("click", async () => {
    try {
        await fetch("/api/auth/logout", { method: "POST" });
    } catch (_) {
        // ignore – we clear client state regardless
    }
    localStorage.removeItem("access_token");
    localStorage.removeItem("user_email");
    localStorage.removeItem("user_id");
    window.location.href = "/";
});
 
// ── New Chat Button ────────────────────────────────────────
 
document.getElementById("newChatBtn").addEventListener("click", () => {
    if (isGenerating) return; // Disallow reset while AI thinking
    
    // Drop the active tracking session
    currentSessionId = null;
    
    // Clear messages and show welcome state
    const messagesArea = document.getElementById("messagesArea");
    const welcomeState = document.getElementById("welcomeState");
    messagesArea.innerHTML = "";
    messagesArea.appendChild(welcomeState);
    welcomeState.style.display = "flex";
    
    // De-highlight sidebar
    loadSessions();
    closeSidebar();
});
 
// ── Textarea Auto-Resize ───────────────────────────────────
 
const chatInput = document.getElementById("chatInput");
 
chatInput.addEventListener("input", () => {
    chatInput.style.height = "auto";
    chatInput.style.height = Math.min(chatInput.scrollHeight, 120) + "px";
});
 
// Send on Enter (Shift+Enter for newline)
chatInput.addEventListener("keydown", (e) => {
    if (e.key === "Enter" && !e.shiftKey) {
        e.preventDefault();
        sendMessage();
    }
});
 
// ── Send Message ───────────────────────────────────────────
 
const sendBtn      = document.getElementById("sendBtn");
const messagesArea = document.getElementById("messagesArea");
const welcomeState = document.getElementById("welcomeState");
 
sendBtn.addEventListener("click", sendMessage);
 
/**
 * Render a message bubble silently (used by history loading).
 * @param {string} content - text content
 * @param {"user"|"assistant"} role
 */
function addMessageSilent(content, role = "user") {
    if (welcomeState) {
        welcomeState.style.display = "none";
    }
    const msgEl = document.createElement("div");
    msgEl.className = `message ${role}`;
    const avatarLabel = role === "user"
        ? (userEmail ? userEmail.charAt(0).toUpperCase() : "U")
        : "AI";
 
    let parsedContent;
    if (role === "assistant") {
        const processed = preprocessContent(content);
        parsedContent = marked.parse(processed);
    } else {
        parsedContent = escapeHtml(content);
    }
 
    msgEl.innerHTML = `
        <div class="message-avatar">${avatarLabel}</div>
        <div class="message-content">${parsedContent}</div>
    `;
    messagesArea.appendChild(msgEl);
    messagesArea.scrollTop = messagesArea.scrollHeight;
}
 
/**
 * Render a message bubble in the messages area.
 * @param {string} content - text content
 * @param {"user"|"assistant"} role
 */
function addMessage(content, role = "user", steps = []) {
    // Hide welcome state on first message
    if (welcomeState) {
        welcomeState.style.display = "none";
    }
 
    const msgEl = document.createElement("div");
    msgEl.className = `message ${role}`;
 
    const avatarLabel = role === "user"
        ? (userEmail ? userEmail.charAt(0).toUpperCase() : "U")
        : "AI";
 
    let parsedContent;
    if (role === "assistant") {
        const processed = preprocessContent(content);
        parsedContent = marked.parse(processed);
    } else {
        parsedContent = escapeHtml(content);
    }
 
    let html = `
        <div class="message-avatar">${avatarLabel}</div>
        <div class="message-content">
            ${parsedContent}
        </div>
    `;
 
    msgEl.innerHTML = html;
    messagesArea.appendChild(msgEl);
    messagesArea.scrollTop = messagesArea.scrollHeight;
}
 
/**
 * Show a typing indicator while the agent is working.
 * @returns {HTMLElement} the indicator element (for later removal)
 */
function showTypingIndicator() {
    const el = document.createElement("div");
    el.className = "message assistant";
    el.id = "typingIndicator";
    el.innerHTML = `
        <div class="message-avatar">AI</div>
        <div class="message-content">
            <div class="loading-dots">
                <span></span><span></span><span></span>
            </div>
        </div>
    `;
    messagesArea.appendChild(el);
    messagesArea.scrollTop = messagesArea.scrollHeight;
    return el;
}
 
/** Remove the typing indicator if present. */
function removeTypingIndicator() {
    const el = document.getElementById("typingIndicator");
    if (el) el.remove();
}
 
let stagedFile = null;
const stagedFileContainer = document.getElementById("stagedFileContainer");
const stagedFileName = document.getElementById("stagedFileName");
const removeStagedFileBtn = document.getElementById("removeStagedFileBtn");
 
/**
 * Send the user's message to the backend via /api/chat.
 */
async function sendMessage() {
    if (isGenerating) return; // UI Lock Protection
    
    const text = chatInput.value.trim();
    const fileToUpload = stagedFile;
    
    if (!text && !fileToUpload) return;
 
    let userMsgText = text;
    if (fileToUpload) {
        userMsgText = `📎 ${fileToUpload.name}\n${text}`;
        
        // 6. Upload Processing State
        const iconEl = document.getElementById("fileIcon");
        const metaEl = document.getElementById("fileMeta");
        iconEl.innerHTML = `<div class="loading-dots" style="transform: scale(0.6); margin-top: -6px;"><span></span><span></span><span></span></div>`;
        metaEl.textContent = "Processing file...";
        document.getElementById("removeStagedFileBtn").style.display = "none";
        document.getElementById("sendBtn").disabled = true;
        stagedFileContainer.classList.remove("upload-error");
    }
 
    // Render user message
    addMessage(userMsgText.trim(), "user");
    chatInput.value = "";
    chatInput.style.height = "auto";
 
    isGenerating = true; // Lock global AI block
    
    // Push local cache tracking blindly ahead of time so UX doesn't freeze
    if (currentSessionId && sessionCache.has(currentSessionId)) {
        sessionCache.get(currentSessionId).push({ role: "user", content: userMsgText });
    }
 
    // Show typing indicator
    showTypingIndicator();
 
    let fileContext = null;
 
    // 1. Upload file if attached
    if (fileToUpload) {
        try {
            const formData = new FormData();
            formData.append("file", fileToUpload);
 
            const uploadRes = await fetch("/api/upload", {
                method: "POST",
                headers: {
                    "Authorization": `Bearer ${accessToken}`
                },
                body: formData,
            });
 
            const uploadData = await uploadRes.json();
            
            if (!uploadRes.ok || !uploadData.success) {
                removeTypingIndicator();
                stagedFileContainer.classList.add("upload-error");
                document.getElementById("fileMeta").textContent = "Failed to upload file";
                document.getElementById("fileIcon").textContent = "⚠️";
                document.getElementById("removeStagedFileBtn").style.display = "flex";
                document.getElementById("sendBtn").disabled = false;
                isGenerating = false;
                return;
            }
            
            // Success: save context for chat
            fileContext = uploadData; // holds 'text', 'summary', 'file_type', etc.
            stagedFileContainer.style.display = "none";
            stagedFile = null;
            document.getElementById("removeStagedFileBtn").style.display = "flex";
            document.getElementById("sendBtn").disabled = false;
            
        } catch (err) {
            removeTypingIndicator();
            stagedFileContainer.classList.add("upload-error");
            document.getElementById("fileMeta").textContent = "Connection error";
            document.getElementById("fileIcon").textContent = "⚠️";
            document.getElementById("removeStagedFileBtn").style.display = "flex";
            document.getElementById("sendBtn").disabled = false;
            isGenerating = false;
            return;
        }
    }
 
    // 2. Call the chat API
    try {
        const payload = { message: text };
        if (currentSessionId) {
            payload.session_id = currentSessionId;
        }
        if (fileContext) {
            payload.file_context = fileContext;
        }
 
        const res = await fetch("/api/chat", {
            method: "POST",
            headers: {
                "Content-Type": "application/json",
                "Authorization": `Bearer ${accessToken}`
            },
            body: JSON.stringify(payload),
        });
 
        const data = await res.json();
        removeTypingIndicator();
 
        if (!res.ok) {
            isGenerating = false;
            addMessage(`❌ Error: ${data.detail || "Unknown API Quota / Model Expiration Fault"}`, "assistant");
            return;
        }
        
        // If this was a totally new chat, trap the generated ID and reload sidebar cleanly
        if (!currentSessionId && data.session_id) {
            currentSessionId = data.session_id;
            sessionCache.set(currentSessionId, [{role: "user", content: userMsgText}]);
        }
 
        addMessage(data.reply, "assistant", data.steps);
        
        // Store into cache silently
        if (sessionCache.has(currentSessionId)) {
            sessionCache.get(currentSessionId).push({role: "assistant", content: data.reply});
        }
        
        // Asynchronously update sidebar UI to flash the newest message immediately inside standard routine
        loadSessions(); 
 
    } catch (err) {
        removeTypingIndicator();
        addMessage(`❌ Connection error: ${err.message}`, "assistant");
    } finally {
        isGenerating = false; // Relinquish mutex
    }
}
 
// ── File Upload Button ─────────────────────────────────────
 
const fileUploadBtn = document.getElementById("fileUploadBtn");
const fileInput     = document.getElementById("fileInput");
 
fileUploadBtn.addEventListener("click", () => {
    fileInput.click();
});
 
fileInput.addEventListener("change", () => {
    const file = fileInput.files[0];
    if (!file) return;
 
    stagedFile = file;
    document.getElementById("stagedFileName").textContent = file.name;
    
    // 3. File Metadata & Size calculation
    let sizeStr = "";
    const kb = file.size / 1024;
    if (kb > 1024) {
        sizeStr = (kb / 1024).toFixed(1) + " MB";
    } else {
        sizeStr = Math.round(kb) + " KB";
    }
    
    // 2. File Type Icons
    const ext = file.name.split('.').pop().toLowerCase();
    let icon = "📁";
    let typeName = "Document";
    
    if (["csv", "xlsx", "xls"].includes(ext)) { icon = "📊"; typeName = "Spreadsheet"; }
    else if (["pdf", "docx", "txt", "md"].includes(ext)) { icon = "📄"; typeName = "Document"; }
    else if (["py", "js", "html", "css", "json", "sql"].includes(ext)) { icon = "💻"; typeName = "Script"; }
    else if (["jpg", "png", "jpeg", "gif", "svg"].includes(ext)) { icon = "🖼️"; typeName = "Image"; }
    
    document.getElementById("fileIcon").textContent = icon;
    document.getElementById("fileMeta").textContent = `${typeName} • ${sizeStr}`;
    
    // Reset any previous errors
    stagedFileContainer.classList.remove("upload-error");
    document.getElementById("removeStagedFileBtn").style.display = "flex";
    
    stagedFileContainer.style.display = "flex";
    
    // Clear the input so selecting the same file again works
    fileInput.value = "";
    chatInput.focus();
});
 
document.getElementById("removeStagedFileBtn").addEventListener("click", () => {
    stagedFile = null;
    stagedFileContainer.style.display = "none";
});
 
// ── Utils ──────────────────────────────────────────────────
 
/** Basic HTML escaping to prevent XSS in user messages. */
function escapeHtml(text) {
    const div = document.createElement("div");
    div.textContent = text;
    return div.innerHTML;
}
 
// Fire history extraction safely when DOM explicitly mounts
window.addEventListener("DOMContentLoaded", () => {
    if (accessToken) {
        loadSessions();
    }
});
 