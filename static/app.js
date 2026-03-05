/* ═══════════════════════════════════════════════════════════
   RepoMind — Frontend Application Logic
   ═══════════════════════════════════════════════════════════ */

const API = "";  // same origin

// ── DOM refs ─────────────────────────────────────────────
const navBtns        = document.querySelectorAll(".nav-btn");
const views          = document.querySelectorAll(".view");
const repoInput      = document.getElementById("repo-url");
const btnIngest      = document.getElementById("btn-ingest");
const ingestStatus   = document.getElementById("ingest-status");
const statsGrid      = document.getElementById("stats-grid");
const statFiles      = document.getElementById("stat-files");
const statUnits      = document.getElementById("stat-units");
const statChunks     = document.getElementById("stat-chunks");
const statusBadge    = document.getElementById("status-badge");
const chatMessages   = document.getElementById("chat-messages");
const chatInput      = document.getElementById("chat-input");
const btnSend        = document.getElementById("btn-send");
const btnGenArch     = document.getElementById("btn-gen-arch");
const archContent    = document.getElementById("arch-content");
const chips          = document.querySelectorAll(".chip");
const toastContainer = document.getElementById("toast-container");
const cachedReposDiv = document.getElementById("cached-repos");
const cachedReposList = document.getElementById("cached-repos-list");

let repoLoaded = false;

// Auto-focus URL input on load + fetch cached repos
window.addEventListener("DOMContentLoaded", () => {
    repoInput.focus();
    fetchCachedRepos();
});

// ── Navigation ───────────────────────────────────────────
navBtns.forEach(btn => {
    btn.addEventListener("click", () => {
        const target = btn.dataset.view;
        navBtns.forEach(b => b.classList.remove("active"));
        btn.classList.add("active");
        views.forEach(v => {
            v.classList.toggle("view--active", v.id === `view-${target}`);
        });
    });
});

// ── Auto-resize textarea ─────────────────────────────────
chatInput.addEventListener("input", () => {
    chatInput.style.height = "auto";
    chatInput.style.height = Math.min(chatInput.scrollHeight, 140) + "px";
});

// ── Helpers ──────────────────────────────────────────────
function setLoading(btn, loading) {
    const text   = btn.querySelector(".btn__text");
    const loader = btn.querySelector(".btn__loader");
    const icon   = btn.querySelector(".btn__icon");
    if (text)   text.hidden   = loading;
    if (icon)   icon.style.display = loading ? 'none' : '';
    if (loader) loader.hidden = !loading;
    btn.disabled = loading;
}

function showIngestStatus(msg, type) {
    ingestStatus.hidden = false;
    ingestStatus.className = `ingest-status ${type}`;
    ingestStatus.innerHTML = type === "loading"
        ? `<span class="spinner"></span> ${msg}`
        : msg;
}

function updateStatusBadge(repo) {
    statusBadge.classList.add("loaded");
    statusBadge.querySelector(".status-text").textContent = repo;
    repoLoaded = true;
}

function showToast(message, type = "info") {
    const el = document.createElement("div");
    el.className = `toast toast--${type}`;
    el.textContent = message;
    toastContainer.appendChild(el);
    setTimeout(() => el.remove(), 4000);
}

function animateCount(element, target) {
    const duration = 600;
    const start = performance.now();
    const from = 0;
    element.classList.add("counting");
    function tick(now) {
        const progress = Math.min((now - start) / duration, 1);
        const eased = 1 - Math.pow(1 - progress, 3);  // ease-out cubic
        element.textContent = Math.round(from + (target - from) * eased);
        if (progress < 1) requestAnimationFrame(tick);
        else element.classList.remove("counting");
    }
    requestAnimationFrame(tick);
}

// ── Cached Repos ─────────────────────────────────────────
async function fetchCachedRepos() {
    try {
        const res = await fetch(`${API}/repos`);
        const data = await res.json();
        if (data.repos && data.repos.length > 0) {
            cachedReposDiv.hidden = false;
            cachedReposList.innerHTML = data.repos.map(name =>
                `<button class="cached-repo-chip" data-repo="${name}">
                    <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M22 19a2 2 0 01-2 2H4a2 2 0 01-2-2V5a2 2 0 012-2h5l2 3h9a2 2 0 012 2z"/></svg>
                    ${name}
                </button>`
            ).join("");
            cachedReposList.querySelectorAll(".cached-repo-chip").forEach(btn => {
                btn.addEventListener("click", () => loadCachedRepo(btn.dataset.repo, btn));
            });
        }
    } catch (e) { /* silently ignore */ }
}

async function loadCachedRepo(repoName, chipEl) {
    chipEl.classList.add("loading");
    chipEl.textContent = "Loading...";
    showToast(`Loading ${repoName}...`, "info");
    try {
        const res = await fetch(`${API}/load-cached`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ repo_name: repoName }),
        });
        const data = await res.json();
        if (!res.ok) throw new Error(data.detail || "Failed to load");
        showIngestStatus(`✅ Loaded <strong>${data.repo}</strong> from cache!`, "success");
        animateCount(statFiles, data.files_scanned);
        animateCount(statUnits, data.code_units);
        animateCount(statChunks, data.chunks_indexed);
        statsGrid.hidden = false;
        updateStatusBadge(data.repo);
        showToast(`✅ ${data.repo} loaded — ${data.chunks_indexed} chunks`, "success");
    } catch (e) {
        showToast(`Error: ${e.message}`, "error");
    } finally {
        fetchCachedRepos();
    }
}

function renderMarkdown(text) {
    return marked.parse(text);
}

function sanitizeMermaid(code) {
    // Fix common AI-generated Mermaid issues
    return code
        // Remove any HTML tags
        .replace(/<[^>]+>/g, "")
        // Fix unquoted node labels with special chars: A(Label (extra)) → A["Label (extra)"]
        .replace(/(\w+)\(([^)]*\([^)]*\)[^)]*)\)/g, '$1["$2"]')
        // Fix arrows with text containing special chars
        .replace(/-->\|([^|]*[()][^|]*)\|/g, (m, label) => `-->|"${label.replace(/"/g, "'")}"|`)
        // Remove trailing semicolons that break some versions
        .replace(/;$/gm, "")
        .trim();
}

async function renderMermaid(container) {
    const pres = container.querySelectorAll("pre code.language-mermaid");
    for (const el of pres) {
        const code = sanitizeMermaid(el.textContent);
        const wrapper = document.createElement("div");
        wrapper.className = "mermaid";
        wrapper.textContent = code;
        el.closest("pre").replaceWith(wrapper);
    }
    const rawBlocks = container.querySelectorAll("code.language-mermaid");
    for (const el of rawBlocks) {
        const code = sanitizeMermaid(el.textContent);
        const wrapper = document.createElement("div");
        wrapper.className = "mermaid";
        wrapper.textContent = code;
        const parent = el.closest("pre") || el.parentElement;
        parent.replaceWith(wrapper);
    }
    try {
        await mermaid.run({ nodes: container.querySelectorAll(".mermaid") });
    } catch (err) {
        // On parse error, show raw code as fallback
        container.querySelectorAll(".mermaid").forEach(el => {
            if (!el.querySelector("svg")) {
                const pre = document.createElement("pre");
                pre.style.cssText = "background:rgba(0,0,0,0.3);padding:16px;border-radius:8px;overflow-x:auto;font-size:0.85rem;color:var(--text-muted)";
                pre.textContent = el.textContent;
                const label = document.createElement("p");
                label.style.cssText = "color:var(--text-muted);font-size:0.78rem;margin-bottom:8px";
                label.textContent = "⚠ Mermaid syntax error — showing raw diagram code:";
                el.innerHTML = "";
                el.appendChild(label);
                el.appendChild(pre);
            }
        });
    }
}

function scrollChatBottom() {
    chatMessages.scrollTo({ top: chatMessages.scrollHeight, behavior: "smooth" });
}

// ── Ingest ───────────────────────────────────────────────
btnIngest.addEventListener("click", async () => {
    const url = repoInput.value.trim();
    if (!url) { repoInput.focus(); return; }

    setLoading(btnIngest, true);
    showIngestStatus("Cloning and indexing — this may take a minute…", "loading");
    statsGrid.hidden = true;

    try {
        const res = await fetch(`${API}/ingest`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ repo_url: url }),
        });
        if (!res.ok) {
            const err = await res.json().catch(() => ({ detail: res.statusText }));
            throw new Error(err.detail || "Ingestion failed");
        }
        const data = await res.json();

        showIngestStatus(`✅ Repository <strong>${data.repo}</strong> indexed successfully!`, "success");
        animateCount(statFiles, data.files_scanned);
        animateCount(statUnits, data.code_units);
        animateCount(statChunks, data.chunks_indexed);
        statsGrid.hidden = false;
        updateStatusBadge(data.repo);
        showToast(`✅ ${data.repo} indexed — ${data.chunks_indexed} chunks`, "success");

        // Reset chat & architecture for new repo
        chatMessages.innerHTML = document.querySelector(".chat-welcome").outerHTML;
        archContent.innerHTML = document.querySelector(".arch-placeholder")?.outerHTML
            || '<div class="arch-placeholder"><span class="arch-placeholder__icon">🏗️</span><p>Click <strong>Generate</strong>.</p></div>';
    } catch (e) {
        showIngestStatus(`❌ ${e.message}`, "error");
        showToast(`Error: ${e.message}`, "error");
    } finally {
        setLoading(btnIngest, false);
    }
});

// Enter to submit URL
repoInput.addEventListener("keydown", (e) => {
    if (e.key === "Enter") btnIngest.click();
});

// Ctrl+K to focus URL input
window.addEventListener("keydown", (e) => {
    if ((e.ctrlKey || e.metaKey) && e.key === "k") {
        e.preventDefault();
        document.querySelector('[data-view="ingest"]').click();
        repoInput.focus();
        repoInput.select();
    }
});

// ── Chat ─────────────────────────────────────────────────
function appendMessage(role, html, sources) {
    // Remove welcome if present
    const welcome = chatMessages.querySelector(".chat-welcome");
    if (welcome) welcome.remove();

    const div = document.createElement("div");
    div.className = `msg msg--${role}`;
    div.innerHTML = html;

    if (sources && sources.length) {
        const details = document.createElement("details");
        details.className = "msg-sources";
        details.innerHTML = `<summary>📂 ${sources.length} source(s)</summary><ul>` +
            sources.map(s =>
                `<li>${s.filename || "?"} :${s.start_line || "?"}–${s.end_line || "?"} (${s.unit_type || ""} ${s.unit_name || ""})</li>`
            ).join("") + "</ul>";
        div.appendChild(details);
    }

    chatMessages.appendChild(div);
    scrollChatBottom();
    return div;
}

function appendLoading() {
    const div = document.createElement("div");
    div.className = "msg msg--ai msg--loading";
    div.id = "loading-msg";
    div.innerHTML = '<span class="dot"></span><span class="dot"></span><span class="dot"></span>';
    chatMessages.appendChild(div);
    scrollChatBottom();
}

function removeLoading() {
    document.getElementById("loading-msg")?.remove();
}

async function sendQuestion(q) {
    if (!q.trim()) return;
    appendMessage("user", q);
    chatInput.value = "";
    chatInput.style.height = "auto";
    appendLoading();

    try {
        const res = await fetch(`${API}/query`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ question: q }),
        });
        const data = await res.json();
        removeLoading();

        const answer = data.answer || "";
        if (answer.includes("429") || answer.includes("RESOURCE_EXHAUSTED") || answer.includes("All API keys exhausted")) {
            // Fallback to Puter.js WITH repo context
            appendMessage("ai", '<em style="color:var(--text-muted)">Backend API quota exhausted. Falling back to Puter AI with repo context...</em>');
            appendLoading();
            try {
                const ctx = data.context || "";
                const puterPrompt = ctx
                    ? `You are a senior software architect. Answer the user\'s question using the following code snippets from their repository.\n\nUser question: ${q}\n\nRelevant code:\n${ctx}`
                    : q;
                const puterRes = await puter.ai.chat(puterPrompt);
                removeLoading();
                const puterText = typeof puterRes === "string" ? puterRes : (puterRes?.message?.content || puterRes?.toString() || "No response");
                const aiDiv = appendMessage("ai", renderMarkdown(puterText), data.sources);
                await renderMermaid(aiDiv);
                showToast("Answered via Puter AI (with repo context)", "info");
            } catch (puterErr) {
                removeLoading();
                appendMessage("ai", `<span style="color:var(--red)">Puter fallback error: ${puterErr.message}</span>`);
            }
        } else {
            const aiDiv = appendMessage("ai", renderMarkdown(answer), data.sources);
            await renderMermaid(aiDiv);
        }
    } catch (e) {
        removeLoading();
        appendMessage("ai", '<em style="color:var(--text-muted)">Backend unreachable. Trying Puter AI...</em>');
        appendLoading();
        try {
            const puterRes = await puter.ai.chat(q);
            removeLoading();
            const puterText = typeof puterRes === "string" ? puterRes : (puterRes?.message?.content || puterRes?.toString() || "No response");
            const aiDiv = appendMessage("ai", renderMarkdown(puterText));
            await renderMermaid(aiDiv);
        } catch (puterErr) {
            removeLoading();
            appendMessage("ai", `<span style="color:var(--red)">Error: ${puterErr.message}</span>`);
        }
    }
}

btnSend.addEventListener("click", () => sendQuestion(chatInput.value));
chatInput.addEventListener("keydown", (e) => {
    if (e.key === "Enter" && !e.shiftKey) {
        e.preventDefault();
        sendQuestion(chatInput.value);
    }
});

chips.forEach(c => c.addEventListener("click", () => {
    // Switch to chat view first
    document.querySelector('[data-view="chat"]').click();
    sendQuestion(c.dataset.q);
}));

// ── Architecture ─────────────────────────────────────────

// Tab switching
const archTabs   = document.querySelectorAll(".arch-tab");
const archPanels = document.querySelectorAll(".arch-panel");
const btnGenImage = document.getElementById("btn-gen-image");
const imagenContent = document.getElementById("imagen-content");

archTabs.forEach(tab => {
    tab.addEventListener("click", () => {
        const target = tab.dataset.archTab;
        archTabs.forEach(t => t.classList.remove("active"));
        tab.classList.add("active");
        archPanels.forEach(p => {
            p.classList.toggle("arch-panel--active", p.id === `panel-${target}`);
        });
    });
});

// Mermaid generation (with Puter.js fallback)
btnGenArch.addEventListener("click", async () => {
    setLoading(btnGenArch, true);
    archContent.innerHTML = '<div class="arch-placeholder"><span class="spinner" style="width:28px;height:28px;border-width:3px;margin:0 auto 14px;display:block"></span><p>Generating Mermaid architecture…</p></div>';

    try {
        const res = await fetch(`${API}/architecture`);
        const data = await res.json();
        const summary = data.summary || "";

        // Check if Gemini returned 429
        if (summary.includes("429") || summary.includes("RESOURCE_EXHAUSTED") || summary.includes("All API keys exhausted")) {
            archContent.innerHTML = '<div class="arch-placeholder"><span class="spinner" style="width:28px;height:28px;border-width:3px;margin:0 auto 14px;display:block"></span><p>Gemini quota exhausted. Generating via Puter AI...</p></div>';
            try {
                const puterPrompt = `Generate a Mermaid flowchart diagram for a software project called "${statusBadge.textContent}".

RULES (CRITICAL):
- Use "graph TD" as the diagram type
- Use simple alphanumeric node IDs like A, B, C, D etc.
- Put ALL labels in square brackets with quotes: A["Label Here"]
- Use simple arrows: A --> B or A -->|"label"| B
- Do NOT use parentheses () in node labels
- Do NOT use special characters in labels
- Include 6-8 nodes showing main modules and data flow
- Wrap the output in a \`\`\`mermaid code block

Example format:
\`\`\`mermaid
graph TD
    A["Module A"] --> B["Module B"]
    B --> C["Module C"]
\`\`\``;
                const puterRes = await puter.ai.chat(puterPrompt);
                const puterText = typeof puterRes === "string" ? puterRes : (puterRes?.message?.content || "");
                archContent.innerHTML = renderMarkdown(puterText);
                await renderMermaid(archContent);
                showToast("Architecture generated via Puter AI", "info");
            } catch (puterErr) {
                archContent.innerHTML = `<p style="color:var(--red)">Puter fallback error: ${puterErr.message}</p>`;
            }
        } else {
            archContent.innerHTML = renderMarkdown(summary);
            await renderMermaid(archContent);
        }
    } catch (e) {
        archContent.innerHTML = `<p style="color:var(--red)">Error: ${e.message}</p>`;
    } finally {
        setLoading(btnGenArch, false);
    }
});

// Imagen generation
btnGenImage.addEventListener("click", async () => {
    setLoading(btnGenImage, true);
    imagenContent.innerHTML = '<div class="arch-placeholder"><span class="spinner" style="width:28px;height:28px;border-width:3px;margin:0 auto 14px;display:block"></span><p>Generating architecture image with Google Imagen…</p></div>';

    try {
        const res = await fetch(`${API}/generate-image`);
        const data = await res.json();

        if (data.image_base64) {
            imagenContent.innerHTML = `
                <div class="imagen-result">
                    <img src="data:image/png;base64,${data.image_base64}" alt="Architecture Diagram" />
                    ${data.description ? `<p>${data.description}</p>` : ""}
                </div>`;
        } else {
            imagenContent.innerHTML = `<div class="arch-placeholder"><p>${data.description || "No image was generated."}</p></div>`;
        }
    } catch (e) {
        imagenContent.innerHTML = `<p style="color:var(--red)">Error: ${e.message}</p>`;
    } finally {
        setLoading(btnGenImage, false);
    }
});

