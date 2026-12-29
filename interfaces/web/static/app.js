const chatMessages = document.getElementById('chat-messages');
const userInput = document.getElementById('user-input');
const sendBtn = document.getElementById('send-btn');
const statusEl = document.getElementById('status');
const modelBadge = document.getElementById('model-badge');

const loadingScreen = document.getElementById('loading-screen');
const loadingBar = document.getElementById('loading-bar');
const loadingText = document.getElementById('loading-text');
const mainApp = document.getElementById('main-app');

let loadingProgress = 0;
const loadingSteps = [
    { name: 'Conectando WebSocket...', weight: 12 },
    { name: 'Cargando proyectos...', weight: 16 },
    { name: 'Cargando atajos...', weight: 14 },
    { name: 'Cargando sistema...', weight: 14 },
    { name: 'Cargando modelo...', weight: 12 },
    { name: 'Iniciando voz...', weight: 10 },
    { name: 'Detectando proyecto activo...', weight: 10 },
];

function setLoadingProgress(stepIndex, extra = 0) {
    const step = loadingSteps[stepIndex];
    if (!step) return;
    
    let base = loadingSteps.slice(0, stepIndex).reduce((sum, s) => sum + s.weight, 0);
    loadingProgress = Math.min(100, base + extra);
    
    loadingBar.style.width = loadingProgress + '%';
    loadingText.textContent = step.name;
}

async function runLoadingSequence() {
    // Step 0: WebSocket
    setLoadingProgress(0);
    connectWebSocket();
    await new Promise(r => setTimeout(r, 500));
    
    // Step 1: Projects
    setLoadingProgress(1);
    await loadProjects();
    await new Promise(r => setTimeout(r, 300));
    
    // Step 2: Shortcuts
    setLoadingProgress(2);
    await loadShortcuts();
    await new Promise(r => setTimeout(r, 200));
    
    // Step 3: System
    setLoadingProgress(3);
    await loadSystem();
    await new Promise(r => setTimeout(r, 200));
    
    // Step 4: Model
    setLoadingProgress(4);
    await loadModel();
    await new Promise(r => setTimeout(r, 200));
    
    // Step 5: Voice
    setLoadingProgress(5);
    initVoiceStatus();
    await new Promise(r => setTimeout(r, 300));
    
    // Step 6: Active Project
    setLoadingProgress(6);
    await loadActiveProject();
    await new Promise(r => setTimeout(r, 300));
    
    // Step 7: Finalizing
    setLoadingProgress(7);
    await new Promise(r => setTimeout(r, 500));
    
    // Fade out and show app
    loadingScreen.classList.add('hidden');
    mainApp.style.display = 'flex';
    await new Promise(r => setTimeout(r, 600));
    loadingScreen.style.display = 'none';
}

let socket = null;
let currentBotBubble = null;
let botThinking = false;

function fmtTime(seconds) {
    const s = Math.max(0, Math.floor(Number(seconds) || 0));
    const m = Math.floor(s / 60);
    return `${m}:${String(s % 60).padStart(2, '0')}`;
}

// ============ WebSocket ============
function connectWebSocket() {
    const protocol = location.protocol === 'https:' ? 'wss' : 'ws';
    socket = new WebSocket(`${protocol}://${location.host}/ws/chat`);

    socket.onopen = () => {
        statusEl.textContent = '🟢 En línea';
        statusEl.classList.add('online');
        statusEl.classList.remove('offline');
    };

    socket.onclose = () => {
        statusEl.textContent = '🔴 Offline';
        statusEl.classList.remove('online');
        statusEl.classList.add('offline');
        setTimeout(connectWebSocket, 3000);
    };

    socket.onerror = (err) => {
        statusEl.textContent = '⚠️ Error';
    };

    socket.onmessage = (event) => {
        const data = JSON.parse(event.data);

        if (data.type === 'token') {
            ensureBotBubble();
            botRawText += data.content;
            // Las acciones llegan como JSON: no se enseña el código interno
            currentBotBubble.querySelector('.bubble').textContent =
                /^\s*[{`]/.test(botRawText) ? 'Un momento…' : botRawText;
            scrollToBottom();
        } else if (data.type === 'action') {
            finishBotBubble(true);
            addActionPanel(data.action, data.content);
            speakWithTTS(`Acción ejecutada: ${data.action}`);
            scrollToBottom();
        } else if (data.type === 'error') {
            finishBotBubble();
            addBotMessage(`⚠️ Error: ${escapeHtml(data.content)}`);
            scrollToBottom();
        } else if (data.type === 'done') {
            finishBotBubble();
            handsFreeLoopTick();
        }
    };
}

function escapeHtml(text) {
    const div = document.createElement('div');
    div.textContent = text;
    return div.innerHTML;
}

let botRawText = '';

function ensureBotBubble() {
    if (!currentBotBubble) {
        botRawText = '';
        currentBotBubble = document.createElement('div');
        currentBotBubble.className = 'message bot';
        currentBotBubble.innerHTML = '<img src="/static/deimos_logo.png" alt="Deimos" class="bot-avatar">';
        const bubble = document.createElement('div');
        bubble.className = 'bubble';
        currentBotBubble.appendChild(bubble);
        chatMessages.appendChild(currentBotBubble);
        botThinking = false;
    }
}

function finishBotBubble(isAction = false) {
    if (currentBotBubble) {
        const bubble = currentBotBubble.querySelector('.bubble');
        const plainText = isAction
            ? botRawText.replace(/`{3}(json)?/g, '').replace(/\{[\s\S]*\}/, '').trim()
            : botRawText;
        if (plainText) {
            bubble.innerHTML = renderMarkdown(plainText);
            speakWithTTS(plainText);
        } else {
            currentBotBubble.remove();
        }
        currentBotBubble = null;
        botRawText = '';
        botThinking = false;
        isBusy = false;
        sendBtn.disabled = false;
        userInput.disabled = false;
        scrollToBottom();
    }
}

function addBotMessage(text) {
    const msg = document.createElement('div');
    msg.className = 'message bot';
    msg.innerHTML = `<img src="/static/deimos_logo.png" alt="Deimos" class="bot-avatar"><div class="bubble">${renderMarkdown(text)}</div>`;
    chatMessages.appendChild(msg);
    scrollToBottom();
}

function addActionPanel(action, content) {
    const panel = document.createElement('div');
    panel.className = 'action-panel';
    panel.innerHTML = `<strong>${action === 'ninguna' ? '⚠️ Sin hacer' : `⚙️ Acción ejecutada: ${escapeHtml(action)}`}</strong><br><div>${renderMarkdown(content)}</div>`;
    const botMsg = document.createElement('div');
    botMsg.className = 'message bot';
    botMsg.innerHTML = `<img src="/static/deimos_logo.png" alt="Deimos" class="bot-avatar">`;
    botMsg.appendChild(panel);
    chatMessages.appendChild(botMsg);
}

function addUserMessage(text) {
    const msg = document.createElement('div');
    msg.className = 'message user';
    msg.innerHTML = `<div class="bubble">${escapeHtml(text)}</div>`;
    chatMessages.appendChild(msg);
    scrollToBottom();
}

function showTyping() {
    const msg = document.createElement('div');
    msg.className = 'message bot';
    msg.innerHTML = `<img src="/static/deimos_logo.png" alt="Deimos" class="bot-avatar"><div class="bubble"><div class="typing-indicator"><span></span><span></span><span></span></div></div>`;
    chatMessages.appendChild(msg);
    currentBotBubble = msg;
    botThinking = true;
    scrollToBottom();
}

// ============ Markdown - simple render ============
function renderMarkdown(text) {
    let html = escapeHtml(text);

    html = html.replace(/^### (.*)$/gm, '<h3>$1</h3>');
    html = html.replace(/^## (.*)$/gm, '<h2>$1</h2>');
    html = html.replace(/^# (.*)$/gm, '<h1>$1</h1>');

    html = html.replace(/\*\*(.+?)\*\*/g, '<strong>$1</strong>');

    html = html.replace(/`([^`]+)`/g, '<code>$1</code>');

    html = html.replace(/^- (.*)$/gm, '<li>$1</li>');
    html = html.replace(/(<li>.*<\/li>)/g, '<ul>$1</ul>');

    html = html.replace(/\n{2,}/g, '<br><br>');
    html = html.replace(/^(?!<) /gm, '&nbsp;');

    return html;
}

// ============ Send message ============
// ============ Voice: escuchar (Vosk offline en servidor) ============
const micBtn = document.getElementById('mic-btn');
const ttsBtn = document.getElementById('tts-btn');
const handsFreeBtn = document.getElementById('hands-free-btn');
let ttsEnabled = false;
let handsFreeEnabled = false;
let handsFreeListening = false;
let isBusy = false; // Deimos procesando o hablando

const HANDS_FREE_STOP_WORDS = ['salir', 'para', 'parar', 'detente', 'detener', 'deja de escuchar', 'termina', 'terminar', 'finalizar'];

async function initVoiceStatus() {
    try {
        const res = await fetch('/api/voice/status');
        const data = await res.json();
        if (data.model_ready) {
            micBtn.title = '🎤 Habla por el micrófono (Vosk offline, listo)';
        } else {
            micBtn.title = '🎤 Cargando modelo de voz...';
        }
    } catch (e) {}
}

micBtn.addEventListener('click', async () => {
    if (micBtn.classList.contains('listening')) return;
    micBtn.classList.add('listening');
    micBtn.textContent = '🎤 Escuchando...';
    const prev = userInput.value;
    addBotMessage('🎤 Escuchando... habla ahora.');
    try {
        const res = await fetch('/api/voice/listen', { method: 'POST' });
        const data = await res.json();
        if (data.text) {
            addUserMessage(`🎤 ${data.text}`);
            await sendRaw(data.text);
        } else {
            addBotMessage(data.error ? escapeHtml(data.error) : 'No te entendí. Inténtalo de nuevo.');
        }
    } catch (e) {
        addBotMessage(`⚠️ Error de voz: ${e.message}`);
    } finally {
        micBtn.classList.remove('listening');
        micBtn.textContent = '🎤 Hablar';
    }
});

// ============ Manos libres: bucle automático escuchar→responder ============
handsFreeBtn.addEventListener('click', () => {
    handsFreeEnabled = !handsFreeEnabled;
    if (handsFreeEnabled) {
        handsFreeBtn.classList.add('handsfree-active');
        handsFreeBtn.textContent = '🔄 Manos libres ON';
        const extra = ttsEnabled ? 'Deimos te hablará y te escuchará. ' : '';
        addBotMessage(`🤖 Modo manos libres activado. ${extra}Di "salir" o "parar" para desactivarlo.`);
        isBusy = false;
        setTimeout(handsFreeLoopTick, 800);
    } else {
        handsFreeBtn.classList.remove('handsfree-active');
        handsFreeBtn.textContent = '🔄 Manos libres';
        handsFreeListening = false;
        speechSynthesis.cancel();
    }
});

function handsFreeLoopTick() {
    if (!handsFreeEnabled || handsFreeListening || isBusy) return;
    if (micBtn.classList.contains('listening')) {
        setTimeout(handsFreeLoopTick, 700);
        return;
    }
    if (speechSynthesis && ttsEnabled && speechSynthesis.speaking) {
        setTimeout(handsFreeLoopTick, 400);
        return;
    }
    handsFreeListening = true;
    (async () => {
        const res = await fetch('/api/voice/listen', { method: 'POST' });
        const data = await res.json();
        if (data && data.error) {
            addBotMessage(escapeHtml(data.error));
            handsFreeEnabled = false;
            handsFreeListening = false;
            handsFreeBtn.classList.remove('handsfree-active');
            handsFreeBtn.textContent = '🔄 Manos libres';
            return;
        }
        const text = (data && data.text || '').trim();
        handsFreeListening = false;
        if (!handsFreeEnabled) return;

        if (!text) {
            setTimeout(handsFreeLoopTick, 600);
            return;
        }

        const lower = text.toLowerCase().replace(/[.,!?]/g, '').trim();
        if (HANDS_FREE_STOP_WORDS.includes(lower)) {
            addBotMessage('🛑 Manos libres desactivado. Aquí estoy por si me escribes.');
            handsFreeBtn.classList.remove('handsfree-active');
            handsFreeBtn.textContent = '🔄 Manos libres';
            handsFreeEnabled = false;
            return;
        }

        addUserMessage(`🎤 ${text}`);
        await sendRaw(text);
    })().catch(() => {
        handsFreeListening = false;
        if (handsFreeEnabled) setTimeout(handsFreeLoopTick, 800);
    });
}

// ============ TTS: Deimos te habla (Web Speech API, offline) ============
ttsBtn.addEventListener('click', () => {
    ttsEnabled = !ttsEnabled;
    if (ttsEnabled) {
        ttsBtn.classList.add('active');
        ttsBtn.textContent = '🗣️ Voz ON';
        speechSynthesis.cancel();
        speakWithTTS('Voz activada. Deimos te hablará.');
    } else {
        ttsBtn.classList.remove('active');
        ttsBtn.textContent = '🗣️ Voz';
        speechSynthesis.cancel();
    }
});

function speakWithTTS(text) {
    if (!ttsEnabled || !('speechSynthesis' in window)) return;
    const cleaned = text
        .replace(/\*\*(.+?)\*\*/g, '$1')
        .replace(/`([^`]+)`/g, '$1')
        .replace(/^#{1,6}\s*/gm, '')
        .replace(/[*_#>|{}\[\]]/g, '')
        .substring(0, 300);
    if (!cleaned.trim()) return;
    speechSynthesis.cancel();
    const utter = new SpeechSynthesisUtterance(cleaned);
    utter.lang = 'es-ES';
    utter.rate = 1.05;
    const voices = speechSynthesis.getVoices();
    const esVoice = voices.find(v => v.lang && v.lang.startsWith('es') && v.localService) ||
                    voices.find(v => v.lang && v.lang.startsWith('es'));
    if (esVoice) utter.voice = esVoice;
    speechSynthesis.speak(utter);
}

// ============ Send raw (reutilizable) ============
async function sendRaw(message) {
    if (!message || !socket || socket.readyState !== WebSocket.OPEN) return;
    isBusy = true;
    userInput.value = '';
    userInput.style.height = 'auto';
    sendBtn.disabled = true;
    userInput.disabled = true;
    showTyping();
    socket.send(JSON.stringify({ message }));
}

function sendMessage() {
    const message = userInput.value.trim();
    if (!message || !socket || socket.readyState !== WebSocket.OPEN) {
        return;
    }

    addUserMessage(message);
    sendRaw(message);
}

sendBtn.addEventListener('click', sendMessage);

userInput.addEventListener('keydown', (e) => {
    if (e.key === 'Enter' && !e.shiftKey) {
        e.preventDefault();
        sendMessage();
    }
});

userInput.addEventListener('input', () => {
    userInput.style.height = 'auto';
    userInput.style.height = Math.min(userInput.scrollHeight, 150) + 'px';
});

// ============ Clear chat ============
document.getElementById('clear-btn').addEventListener('click', () => {
    chatMessages.innerHTML = '';
    addBotMessage('Conversación limpiada. ¿En qué te ayudo?');
});

// ============ Scroll ============
function scrollToBottom() {
    chatMessages.scrollTop = chatMessages.scrollHeight;
}

// ============ Shortcuts ============
async function loadShortcuts() {
    try {
        const res = await fetch('/api/shortcuts');
        const data = await res.json();
        const list = document.getElementById('shortcuts-list');
        if (!data.shortcuts || data.shortcuts.length === 0) {
            list.innerHTML = '<div class="loading">Sin atajos configurados</div>';
            return;
        }
        list.innerHTML = data.shortcuts.map(s => `
            <button class="shortcut-btn${s.exists ? '' : ' disabled'}" data-key="${escapeHtml(s.key)}" ${s.exists ? '' : 'disabled'}>
                ${s.icon} ${escapeHtml(s.label)}
            </button>
        `).join('');
        list.querySelectorAll('.shortcut-btn:not(.disabled)').forEach(btn => {
            btn.addEventListener('click', async () => {
                btn.disabled = true;
                const orig = btn.textContent;
                btn.textContent = '🚀 Abriendo...';
                try {
                    await fetch('/api/shortcuts/launch', {
                        method: 'POST',
                        headers: { 'Content-Type': 'application/json' },
                        body: JSON.stringify({ key: btn.dataset.key }),
                    });
                } catch (e) {}
                setTimeout(() => {
                    btn.disabled = false;
                    btn.textContent = orig;
                }, 1500);
            });
        });
    } catch (e) {
        document.getElementById('shortcuts-list').innerHTML = '<div class="loading">Error cargando atajos</div>';
    }
}

// ============ Load sidebar data ============
let pjFolders = [];
let pjShowHidden = false;
let pjLastData = null;
let pjCollapsed = new Set(JSON.parse(localStorage.getItem('deimos_pj_collapsed') || '[]'));

function pjSaveCollapsed() {
    localStorage.setItem('deimos_pj_collapsed', JSON.stringify([...pjCollapsed]));
}

// ============ Confirmación para eliminar carpeta ============
const pjDeleteModal = document.getElementById('pj-delete-modal');
const pjDeleteName = document.getElementById('pj-delete-folder-name');
const pjDeleteConfirm = document.getElementById('pj-delete-confirm');
let pjDeletePendingId = null;

function openPjDeleteModal(folderId, folderName) {
    pjDeletePendingId = folderId;
    pjDeleteName.textContent = `"${folderName}"`;
    pjDeleteModal.classList.remove('hidden');
}

function closePjDeleteModal() {
    pjDeleteModal.classList.add('hidden');
    pjDeletePendingId = null;
}

pjDeleteConfirm.addEventListener('click', async () => {
    if (!pjDeletePendingId) return;
    const id = pjDeletePendingId;
    closePjDeleteModal();
    await fetch('/api/project-manager/folder/delete', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ id }),
    });
    loadProjects();
});

pjDeleteModal.querySelectorAll('[data-pj-close]').forEach(el => {
    el.addEventListener('click', closePjDeleteModal);
});

document.addEventListener('keydown', (e) => {
    if (e.key === 'Escape' && pjDeletePendingId) closePjDeleteModal();
});

async function loadProjects() {
    try {
        const res = await fetch('/api/project-manager');
        const data = await res.json();
        pjLastData = data;
        pjFolders = data.folders || [];
        renderProjects(data);
    } catch (e) {
        document.getElementById('projects-list').innerHTML = '<div class="loading">Error cargando proyectos</div>';
    }
}

function projectItemHtml(p) {
    const opts = ['<option value="">Proyectos</option>']
        .concat(pjFolders.map(f =>
            `<option value="${escapeHtml(f.id)}"${f.id === p.group ? ' selected' : ''}>📁 ${escapeHtml(f.name)}</option>`))
        .join('');
    return `
        <div class="project-item" data-path="${escapeHtml(p.path)}">
            <div class="project-head">
                <div class="project-name">${escapeHtml(p.name)}</div>
                <div class="project-move-box">
                    <select class="pj-move" title="Mover a carpeta">${opts}</select>
                    <button class="pj-hide" title="Quitar del menú">🙈</button>
                </div>
            </div>
            <div class="project-desc">${escapeHtml(p.description || '')}</div>
            <div class="project-meta">${Object.keys(p.languages || {}).join(', ') || 'Sin lenguajes'} • ${p.files} archivos</div>
        </div>`;
}

function hiddenItemHtml(p) {
    return `
        <div class="project-item pj-hidden-item">
            <div class="project-head">
                <div class="project-name">${escapeHtml(p.name)}</div>
                <button class="pj-restore" title="Volver a mostrar">↩</button>
            </div>
            <div class="project-meta">${Object.keys(p.languages || {}).join(', ') || 'Sin lenguajes'} • ${p.files} archivos</div>
        </div>`;
}

function renderProjects(data) {
    const list = document.getElementById('projects-list');
    const projects = data.projects || [];
    const visible = projects.filter(p => !p.hidden);
    const hidden = projects.filter(p => p.hidden);
    let html = '';

    pjFolders.forEach(f => {
        const items = visible.filter(p => p.group === f.id);
        const collapsed = pjCollapsed.has(f.id);
        html += `<div class="pj-group">
            <div class="pj-group-head" data-folder="${escapeHtml(f.id)}" title="Pulsar para desplegar/replegar">
                <span class="pj-group-name">📁 ${escapeHtml(f.name)}</span>
                <span class="pj-caret">${collapsed ? '▸' : '▾'}</span>
                <button class="pj-del-folder" data-id="${escapeHtml(f.id)}" title="Eliminar carpeta (los proyectos pasan a 'Proyectos')">✕</button>
            </div>
            <div class="pj-group-body ${collapsed ? 'collapsed' : ''}">${items.length ? items.map(p => projectItemHtml(p)).join('') : '<div class="pj-empty">Vacía</div>'}</div>
        </div>`;
    });

    const ungrouped = visible.filter(p => !p.group || !pjFolders.some(f => f.id === p.group));
    const baseCollapsed = pjCollapsed.has('__base');
    html += `<div class="pj-group">
        <div class="pj-group-head" data-folder="__base" title="Pulsar para desplegar/replegar">
            <span class="pj-group-name">📂 Proyectos</span>
            <span class="pj-caret">${baseCollapsed ? '▸' : '▾'}</span>
        </div>
        <div class="pj-group-body ${baseCollapsed ? 'collapsed' : ''}">${ungrouped.length ? ungrouped.map(p => projectItemHtml(p)).join('') : '<div class="pj-empty">Nada aquí</div>'}</div>
    </div>`;

    const hidBtn = document.getElementById('pj-hidden-toggle');
    if (hidden.length) {
        hidBtn.classList.remove('hidden');
        hidBtn.textContent = `🙈 Ocultos (${hidden.length})`;
        if (pjShowHidden) {
            html += `<div class="pj-hidden-box">${hidden.map(p => hiddenItemHtml(p)).join('')}</div>`;
        }
    } else {
        hidBtn.classList.add('hidden');
        pjShowHidden = false;
    }

    list.innerHTML = html;

    list.querySelectorAll('.pj-group-head').forEach(head => {
        head.addEventListener('click', (e) => {
            if (e.target.closest('.pj-del-folder')) return;
            const id = head.dataset.folder || '';
            if (pjCollapsed.has(id)) pjCollapsed.delete(id);
            else pjCollapsed.add(id);
            pjSaveCollapsed();
            if (pjLastData) renderProjects(pjLastData);
        });
    });

    list.querySelectorAll('.pj-del-folder').forEach(btn => {
        btn.addEventListener('click', (e) => {
            e.stopPropagation();
            const folder = pjFolders.find(f => f.id === btn.dataset.id);
            openPjDeleteModal(btn.dataset.id, folder ? folder.name : 'esta carpeta');
        });
    });

    list.querySelectorAll('.pj-move').forEach(sel => {
        sel.addEventListener('change', async () => {
            const item = sel.closest('.project-item');
            await fetch('/api/project-manager/project/move', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ path: item.dataset.path, folder: sel.value }),
            });
            loadProjects();
        });
    });

    list.querySelectorAll('.pj-hide').forEach(btn => {
        btn.addEventListener('click', async () => {
            const item = btn.closest('.project-item');
            await fetch('/api/project-manager/project/hide', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ path: item.dataset.path }),
            });
            loadProjects();
        });
    });

    list.querySelectorAll('.pj-restore').forEach(btn => {
        btn.addEventListener('click', async () => {
            const item = btn.closest('.project-item');
            await fetch('/api/project-manager/project/restore', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ path: item.dataset.path }),
            });
            loadProjects();
        });
    });
}

document.getElementById('pj-add-project').addEventListener('click', async () => {
    const path = prompt('Ruta de la carpeta del proyecto:');
    if (!path || !path.trim()) return;
    const res = await fetch('/api/project-manager/project/add', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ path: path.trim() }),
    });
    const data = await res.json();
    if (!data.ok) alert(data.error || 'No se pudo añadir el proyecto.');
    loadProjects();
});

document.getElementById('pj-add-folder').addEventListener('click', async () => {
    const name = prompt('Nombre de la carpeta:');
    if (!name || !name.trim()) return;
    const res = await fetch('/api/project-manager/folder', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ name: name.trim() }),
    });
    const data = await res.json();
    if (!data.ok) alert(data.error || 'No se pudo crear la carpeta.');
    loadProjects();
});

document.getElementById('pj-hidden-toggle').addEventListener('click', () => {
    pjShowHidden = !pjShowHidden;
    if (pjLastData) renderProjects(pjLastData);
});

async function loadSystem() {
    try {
        const res = await fetch('/api/system');
        const data = await res.json();
        document.getElementById('system-info').textContent = (data.info || 'Disponible').replace(/\*\*/g, '');
    } catch (e) {
        document.getElementById('system-info').textContent = 'No disponible';
    }
}

async function loadActiveProject() {
    try {
        const res = await fetch('/api/project/active');
        const data = await res.json();
        const box = document.getElementById('active-project');
        if (!data.active) {
            box.innerHTML = '<div class="loading">Sin proyecto activo detectado</div>';
            return;
        }
        let html = `
            <div class="active-project-card">
                <div class="active-project-header">
                    <span class="active-project-badge">${data.source}</span>
                    <span class="active-project-confidence">${Math.round(data.confidence * 100)}%</span>
                </div>
                <div class="active-project-name">${escapeHtml(data.project_name)}</div>
                <div class="active-project-path" title="${escapeHtml(data.project_path)}">${escapeHtml(data.project_path)}</div>
        `;
        if (data.current_task) {
            html += `<div class="active-project-task">📋 ${escapeHtml(data.current_task)}</div>`;
        }
        if (data.decisions && data.decisions.length) {
            html += `<div class="active-project-decisions">💡 ${data.decisions.length} decisión(es)</div>`;
        }
        if (data.notes) {
            html += `<div class="active-project-notes">${escapeHtml(data.notes.substring(0, 80))}...</div>`;
        }
        html += `
                <div class="active-project-actions">
                    <button class="secondary-btn small" onclick="setProjectTask()">📝 Tarea</button>
                    <button class="secondary-btn small" onclick="addProjectDecision()">💡 Decisión</button>
                    <button class="secondary-btn small" onclick="setProjectNotes()">📝 Notas</button>
                    <button class="secondary-btn small" onclick="refreshProject()">🔄</button>
                </div>
            </div>
        `;
        box.innerHTML = html;
    } catch (e) {
        document.getElementById('active-project').innerHTML = '<div class="loading">Error</div>';
    }
}

async function setProjectTask() {
    const task = prompt('Tarea actual:');
    if (task) {
        await fetch('/api/project/task', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ task })
        });
        loadActiveProject();
    }
}

async function addProjectDecision() {
    const decision = prompt('Decisión a registrar:');
    if (decision) {
        await fetch('/api/project/decision', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ decision })
        });
        loadActiveProject();
    }
}

async function setProjectNotes() {
    const notes = prompt('Notas del proyecto:');
    if (notes) {
        await fetch('/api/project/notes', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ notes })
        });
        loadActiveProject();
    }
}

async function refreshProject() {
    await fetch('/api/project/detect', { method: 'POST' });
    loadActiveProject();
}

async function loadModel() {
    try {
        const res = await fetch('/api/models');
        const data = await res.json();
        if (data.models && data.models.length) {
            modelBadge.textContent = `Modelo: ${data.models[0].split(':')[0]}`;
        }
    } catch (e) {}
}

// ============ Pestañas Chat / Música / Vídeo / Calendario ============
const tabTitles = { 
    chat: 'Conversación con Deimos', 
    music: 'Reproductor de música', 
    video: 'Reproductor de vídeo',
    gallery: '🖼️ Galería de Fotos y Vídeos',
    calendar: '📅 Calendario'
};
document.querySelectorAll('.tab-btn').forEach(btn => {
    btn.addEventListener('click', () => {
        document.querySelectorAll('.tab-btn').forEach(b => b.classList.remove('active'));
        btn.classList.add('active');
        document.querySelectorAll('.tab-panel').forEach(p => p.classList.add('hidden'));
        document.getElementById('tab-' + btn.dataset.tab).classList.remove('hidden');
        document.getElementById('panel-title').textContent = tabTitles[btn.dataset.tab];
        if (btn.dataset.tab === 'music') initMusicTab();
        if (btn.dataset.tab === 'video') loadVideoCollections();
        if (btn.dataset.tab === 'gallery') initGalleryTab();
        if (btn.dataset.tab === 'calendar') initCalendarTab();
    });
});

// ============ MÚSICA ============
const audioPlayer = document.getElementById('audio-player');
const musicNow = document.getElementById('music-now');
const playlistNameInput = document.getElementById('playlist-name');
let playlist = [];   // {name, path, ext, size}
let currentTrackIndex = -1;

// Lista guardada de canciones (biblioteca local) y resultados del último escaneo
let musicLibrary = JSON.parse(localStorage.getItem('deimos_music_library') || '[]');
let lastScanFiles = [];

function saveMusicLibrary() {
    localStorage.setItem('deimos_music_library', JSON.stringify(musicLibrary));
}

// Sub-vistas de música: Playlist / Canciones / Escanear
document.querySelectorAll('.mn-btn').forEach(btn => {
    btn.addEventListener('click', () => {
        document.querySelectorAll('.mn-btn').forEach(b => b.classList.remove('active'));
        btn.classList.add('active');
        document.querySelectorAll('.mv-panel').forEach(p => p.classList.add('hidden'));
        const panel = document.getElementById('mv-' + btn.dataset.mview);
        if (panel) panel.classList.remove('hidden');
    });
});

function fmtSize(bytes) {
    if (!bytes) return '';
    if (bytes > 1024 * 1024 * 1024) return (bytes / (1024 * 1024 * 1024)).toFixed(1) + ' GB';
    if (bytes > 1024 * 1024) return (bytes / (1024 * 1024)).toFixed(1) + ' MB';
    return (bytes / 1024).toFixed(0) + ' KB';
}

function mediaSrc(path) {
    return '/media/file?path=' + encodeURIComponent(path);
}

function coverSrc(path) {
    return '/media/cover?path=' + encodeURIComponent(path);
}

// Género de una mini-portada en función de la ruta
function thumbColor(path) {
    const s = path.toLowerCase();
    let h = 0;
    for (let i = 0; i < s.length; i++) h = (h * 31 + s.charCodeAt(i)) >>> 0;
    return h % 360;
}

function coverThumb(path) {
    const name = (path.split(/[\\/]/).pop() || '');
    const ch = (name.charAt(0) || '♪').toUpperCase();
    const hue = thumbColor(path);
    const fb = `<span class="tcover-fb hidden" style="background:linear-gradient(135deg,hsl(${hue},68%,52%),hsl(${(hue + 40) % 360},72%,32%))">${escapeHtml(ch)}</span>`;
    return `<img class="tcover" src="${coverSrc(path)}&t=${Date.now()}" alt="" loading="lazy" onerror="this.classList.add('hidden'); this.nextElementSibling.classList.remove('hidden');">${fb}`;
}

const heroTitle = document.getElementById('hero-title');
const heroControls = document.getElementById('hero-controls');
const heroToggle = document.getElementById('hero-toggle');
const heroRange = document.getElementById('hero-range');
const heroCur = document.getElementById('hero-cur');
const heroTotal = document.getElementById('hero-total');

function setNowPlaying(name) {
    musicNow.textContent = name;
    if (heroTitle) heroTitle.textContent = name;
}

function playTrack(index) {
    if (!playlist.length) return;
    currentTrackIndex = ((index % playlist.length) + playlist.length) % playlist.length;
    const track = playlist[currentTrackIndex];
    audioPlayer.src = mediaSrc(track.path);
    setNowPlaying(track.name);
    if (heroControls) heroControls.classList.remove('hidden');
    updateCover();
    renderPlaylistTracks(true);
    audioPlayer.play().catch(() => {});
}

const coverImg = document.getElementById('music-cover-img');
const coverPlaceholder = document.getElementById('cover-placeholder');
const barCoverImg = document.getElementById('bar-cover-img');
const barCoverPh = document.getElementById('bar-ph');

function setBarCover(visible) {
    if (!barCoverImg || !barCoverPh) return;
    barCoverImg.classList.toggle('hidden', !visible);
    barCoverPh.classList.toggle('hidden', visible);
}

function updateCover() {
    const track = playlist[currentTrackIndex];
    if (track && track.path) {
        const src = coverSrc(track.path) + '&t=' + Date.now();
        coverImg.src = src;
        coverImg.classList.remove('hidden');
        coverPlaceholder.classList.add('hidden');
        coverImg.onerror = () => {
            coverImg.classList.add('hidden');
            coverPlaceholder.classList.remove('hidden');
        };
        if (barCoverImg) barCoverImg.src = src;
        setBarCover(true);
        if (barCoverImg) barCoverImg.onerror = () => setBarCover(false);
    } else {
        coverImg.classList.add('hidden');
        coverPlaceholder.classList.remove('hidden');
        setBarCover(false);
    }
}

const spRange = document.getElementById('sp-range');
const spCur = document.getElementById('sp-cur');
const spTotal = document.getElementById('sp-total');
const spToggle = document.getElementById('sp-toggle');
const spPrev = document.getElementById('sp-prev');
const spNext = document.getElementById('sp-next');
const spRepeat = document.getElementById('sp-repeat');
const spShuffle = document.getElementById('sp-shuffle');
let repeatMode = 'off'; // off | one | all
let shuffleOn = false;

audioPlayer.addEventListener('timeupdate', () => {
    if (!audioPlayer.duration) return;
    const cur = audioPlayer.currentTime;
    spCur.textContent = fmtTime(cur);
    spTotal.textContent = fmtTime(audioPlayer.duration);
    spRange.value = (cur / audioPlayer.duration) * 100;
    spRange.style.setProperty('--progress', spRange.value + '%');
    if (heroCur) heroCur.textContent = fmtTime(cur);
    if (heroTotal) heroTotal.textContent = fmtTime(audioPlayer.duration);
    if (heroRange) {
        heroRange.value = (cur / audioPlayer.duration) * 100;
        heroRange.style.setProperty('--progress', heroRange.value + '%');
    }
});

audioPlayer.addEventListener('loadedmetadata', () => {
    spTotal.textContent = fmtTime(audioPlayer.duration || 0);
    spRange.style.setProperty('--progress', '0%');
    if (heroTotal) heroTotal.textContent = fmtTime(audioPlayer.duration || 0);
    if (heroCur) heroCur.textContent = '0:00';
    if (heroRange) {
        heroRange.value = 0;
        heroRange.style.setProperty('--progress', '0%');
    }
    const track = playlist[currentTrackIndex];
    if (track) {
        track.duration = audioPlayer.duration || undefined;
        renderPlaylistTracks();
    }
});

audioPlayer.addEventListener('play', () => {
    spToggle.textContent = '⏸';
    if (heroToggle) heroToggle.textContent = '⏸';
});
audioPlayer.addEventListener('pause', () => {
    spToggle.textContent = '▶';
    if (heroToggle) heroToggle.textContent = '▶';
});
audioPlayer.addEventListener('ended', () => {
    if (repeatMode === 'one') {
        audioPlayer.currentTime = 0;
        audioPlayer.play();
        return;
    }
    if (shuffleOn && playlist.length > 1) {
        let idx;
        do { idx = Math.floor(Math.random() * playlist.length); } while (idx === currentTrackIndex);
        playTrack(idx);
    } else if (playlist.length) {
        playTrack(currentTrackIndex + 1);
    }
});

spRange.addEventListener('input', () => {
    spRange.style.setProperty('--progress', Number(spRange.value) + '%');
    if (!audioPlayer.duration) return;
    audioPlayer.currentTime = (Number(spRange.value) / 100) * audioPlayer.duration;
});

if (heroRange) {
    heroRange.addEventListener('input', () => {
        heroRange.style.setProperty('--progress', Number(heroRange.value) + '%');
        if (!audioPlayer.duration) return;
        audioPlayer.currentTime = (Number(heroRange.value) / 100) * audioPlayer.duration;
    });
}

spToggle.addEventListener('click', () => {
    if (!playlist.length) return;
    if (audioPlayer.paused) {
        audioPlayer.play();
    } else {
        audioPlayer.pause();
    }
});

heroToggle.addEventListener('click', () => {
    if (!playlist.length) return;
    if (audioPlayer.paused) {
        audioPlayer.play();
    } else {
        audioPlayer.pause();
    }
});

spPrev.addEventListener('click', () => {
    if (audioPlayer.currentTime > 3) {
        audioPlayer.currentTime = 0;
        return;
    }
    playTrack(currentTrackIndex - 1);
});

spNext.addEventListener('click', () => {
    if (shuffleOn && playlist.length > 1) {
        let idx;
        do { idx = Math.floor(Math.random() * playlist.length); } while (idx === currentTrackIndex);
        playTrack(idx);
    } else {
        playTrack(currentTrackIndex + 1);
    }
});

spRepeat.addEventListener('click', () => {
    repeatMode = repeatMode === 'off' ? 'one' : (repeatMode === 'one' ? 'all' : 'off');
    spRepeat.classList.toggle('active', repeatMode !== 'off');
    spRepeat.title = repeatMode === 'one' ? 'Repetir una' : (repeatMode === 'all' ? 'Repetir todas' : 'Repetir: off');
    spRepeat.textContent = repeatMode === 'one' ? '🔂' : '🔁';
});

spShuffle.addEventListener('click', () => {
    shuffleOn = !shuffleOn;
    spShuffle.classList.toggle('active', shuffleOn);
});

function renderPlaylistTracks(scrollActive = false) {
    const box = document.getElementById('playlist-tracks');
    const countEl = document.getElementById('queue-count');
    if (countEl) countEl.textContent = `${playlist.length} ${playlist.length === 1 ? 'tema' : 'temas'}`;
    if (!playlist.length) {
        box.innerHTML = '<div class="loading">Añade canciones con "＋ Playlist" para formar tu lista.</div>';
        return;
    }
    box.innerHTML = playlist.map((t, i) => `
        <div class="track-item${i === currentTrackIndex ? ' playing' : ''}" data-i="${i}">
            <div class="tthumb-wrap">${coverThumb(t.path)}</div>
            <div class="tinfo">
                <div class="tname">${escapeHtml(t.name)}</div>
                <div class="tdur">${t.duration ? fmtTime(t.duration) : fmtSize(t.size || 0)}</div>
            </div>
            <button class="track-btn" data-act="up" title="Subir">↑</button>
            <button class="track-btn" data-act="down" title="Bajar">↓</button>
            <button class="track-btn danger" data-act="del" title="Quitar de la playlist">✕</button>
        </div>
    `).join('');
    box.querySelectorAll('.track-item').forEach(row => {
        const i = Number(row.dataset.i);
        row.querySelector('.tname').addEventListener('click', () => playTrack(i));
        row.querySelector('.tthumb-wrap').addEventListener('click', () => playTrack(i));
        row.querySelector('[data-act="up"]').addEventListener('click', () => moveTrack(i, -1));
        row.querySelector('[data-act="down"]').addEventListener('click', () => moveTrack(i, 1));
        row.querySelector('[data-act="del"]').addEventListener('click', () => removeTrack(i));
    });
    if (scrollActive) {
        const active = box.querySelector('.track-item.playing');
        if (active) active.scrollIntoView({ block: 'nearest' });
    }
}

function moveTrack(i, dir) {
    const j = i + dir;
    if (j < 0 || j >= playlist.length) return;
    [playlist[i], playlist[j]] = [playlist[j], playlist[i]];
    if (currentTrackIndex === i) currentTrackIndex = j;
    else if (currentTrackIndex === j) currentTrackIndex = i;
    renderPlaylistTracks();
}

function removeTrack(i) {
    playlist.splice(i, 1);
    if (currentTrackIndex === i) {
        currentTrackIndex = -1;
        audioPlayer.pause();
        audioPlayer.removeAttribute('src');
        setNowPlaying('Ninguna canción cargada');
        updateCover();
        if (heroControls) heroControls.classList.add('hidden');
    } else if (currentTrackIndex > i) {
        currentTrackIndex -= 1;
    }
    renderPlaylistTracks();
}

document.getElementById('cover-file').addEventListener('change', async (e) => {
    const file = e.target.files[0];
    const track = playlist[currentTrackIndex];
    if (!file || !track) {
        addBotMessage('⚠️ Reproduce una canción antes de añadir su imagen.');
        e.target.value = '';
        return;
    }
    const reader = new FileReader();
    reader.onload = async () => {
        const res = await fetch('/api/media/cover', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ path: track.path, data: reader.result }),
        });
        const data = await res.json();
        if (data.ok) {
            updateCover();
            renderPlaylistTracks();
            addBotMessage(`🖼️ Portada actualizada en "${track.name}".`);
        } else {
            addBotMessage(`⚠️ ${data.error || 'No se pudo guardar la portada.'}`);
        }
    };
    reader.readAsDataURL(file);
    e.target.value = '';
});

function coverThumbFromUrl(url) {
    return `<img class="vcard-img" src="${url}" alt="" loading="lazy" onerror="this.classList.add('hidden'); this.nextElementSibling.classList.remove('hidden');"><span class="vcard-ph">🎼</span>`;
}

let activePlaylistName = '';

function updateActivePlaylist() {
    document.querySelectorAll('.ms-plist-item').forEach(el => {
        el.classList.toggle('active', el.dataset.name === activePlaylistName);
    });
}

function renderPlaylistSaved(playlists) {
    const box = document.getElementById('playlist-saved');
    if (!playlists.length) {
        box.innerHTML = '<div class="loading">No hay playlists guardadas.</div>';
        return;
    }
    box.innerHTML = playlists.map((pl, pi) => {
        const coverUrl = pl.has_cover
            ? `/media/cover?path=${encodeURIComponent('playlist:' + pl.name)}`
            : '';
        const coverHtml = coverUrl
            ? `<img src="${coverUrl}" alt="" loading="lazy" onerror="this.classList.add('hidden'); this.nextElementSibling.classList.remove('hidden');"><span class="ph hidden">🎼</span>`
            : `<span class="ph">🎼</span>`;
        return `
        <div class="ms-plist-item" data-name="${escapeHtml(pl.name)}" data-pi="${pi}" title="Reproducir ${escapeHtml(pl.name)}">
            <div class="ms-plist-cover">
                ${coverHtml}
                <button class="ms-plist-play" title="Reproducir playlist">▶</button>
            </div>
            <div class="ms-plist-info">
                <div class="ms-plist-name">${escapeHtml(pl.name)}</div>
                <div class="ms-plist-meta">${pl.count} ${pl.count === 1 ? 'tema' : 'temas'}</div>
            </div>
            <div class="ms-plist-tools">
                <button class="track-btn" data-plact="cover" title="Poner/cambiar portada">🖼️</button>
                <button class="track-btn" data-plact="up" title="Mover arriba">↑</button>
                <button class="track-btn" data-plact="down" title="Mover abajo">↓</button>
                <button class="track-btn" data-plact="rename" title="Renombrar">✏️</button>
                <button class="track-btn danger" data-plact="del" title="Eliminar">🗑</button>
            </div>
        </div>`;
    }).join('');

    updateActivePlaylist();

    box.querySelectorAll('.ms-plist-item').forEach(el => {
        el.addEventListener('click', async (ev) => {
            if (ev.target.closest('button')) return;
            const name = el.dataset.name;
            const res = await fetch(`/api/media/playlists`);
            const data = await res.json();
            const found = (data.playlists || []).find(p => p.name === name);
            if (!found || !found.items.length) {
                addBotMessage(`⚠️ La playlist "${name}" está vacía.`);
                return;
            }
            // Cierra detalles de otras playlists
            document.querySelectorAll('.pl-detail').forEach(d => d.remove());
            document.querySelectorAll('.ms-plist-item.expanded').forEach(x => x.classList.remove('expanded'));

            // Carga la playlist en la cola ("Escuchando ahora")
            playlist = found.items;
            currentTrackIndex = -1;
            activePlaylistName = name;
            renderPlaylistTracks();
            updateActivePlaylist();
            playTrack(0);

            // Muestra sus canciones desplegadas debajo
            el.classList.add('expanded');
            const detail = document.createElement('div');
            detail.className = 'pl-detail';
            detail.innerHTML = found.items.map((t, i) => `
                <div class="pl-detail-row">
                    <span class="pl-detail-num">${i + 1}</span>
                    <span class="pl-detail-name" title="${escapeHtml(t.path)}">${escapeHtml(t.name)}</span>
                    <button class="track-btn" data-i="${i}" title="Reproducir">▶</button>
                </div>`).join('');
            el.after(detail);
            detail.querySelectorAll('.track-btn').forEach(btn => {
                btn.addEventListener('click', () => playTrack(Number(btn.dataset.i)));
            });
        });
    });

    box.querySelectorAll('.ms-plist-play').forEach(btn => {
        btn.addEventListener('click', (ev) => {
            ev.stopPropagation();
            btn.closest('.ms-plist-item').click();
        });
    });

    box.querySelectorAll('.ms-plist-item .track-btn[data-plact]').forEach(btn => {
        btn.addEventListener('click', async (ev) => {
            ev.stopPropagation();
            const act = btn.dataset.plact;
            const plItem = btn.closest('.ms-plist-item');
            const plName = plItem.dataset.name;
            const resAll = await fetch('/api/media/playlists');
            const data = await resAll.json();
            const list = data.playlists || [];
            const i = list.findIndex(p => p.name === plName);

            if (act === 'cover') {
                pendingCoverFor = { kind: 'playlist', key: `playlist:${plName}` };
                document.getElementById('cover-target-file').click();
                return;
            }

            if (act === 'up' && i > 0) {
                [list[i - 1], list[i]] = [list[i], list[i - 1]];
                await fetch('/api/media/playlists/reorder', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({ names: list.map(p => p.name) }),
                });
            } else if (act === 'down' && i >= 0 && i < list.length - 1) {
                [list[i + 1], list[i]] = [list[i], list[i + 1]];
                await fetch('/api/media/playlists/reorder', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({ names: list.map(p => p.name) }),
                });
            } else if (act === 'rename') {
                const newName = prompt('Nuevo nombre de la playlist:', plName);
                if (newName && newName.trim()) {
                    await fetch('/api/media/playlists/rename', {
                        method: 'POST',
                        headers: { 'Content-Type': 'application/json' },
                        body: JSON.stringify({ old: plName, new: newName.trim() }),
                    });
                    if (activePlaylistName === plName) activePlaylistName = newName.trim();
                }
            } else if (act === 'del') {
                if (confirm(`¿Eliminar la playlist "${plName}"?`)) {
                    await fetch('/api/media/playlists/delete', {
                        method: 'POST',
                        headers: { 'Content-Type': 'application/json' },
                        body: JSON.stringify({ name: plName }),
                    });
                    if (activePlaylistName === plName) activePlaylistName = '';
                }
            }
            loadSavedPlaylists();
        });
    });
}

let pendingCoverFor = null; // {path, key}   key se usa como clave de portada

document.getElementById('cover-target-file').addEventListener('change', async (e) => {
    const file = e.target.files[0];
    const target = pendingCoverFor;
    e.target.value = '';
    pendingCoverFor = null;
    if (!file || !target) return;
    const reader = new FileReader();
    reader.onload = async () => {
        const res = await fetch('/api/media/cover', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ path: target.key, data: reader.result }),
        });
        const data = await res.json();
        if (data.ok) {
            addBotMessage(`🖼️ Imagen actualizada.`);
            // Force cache bust by adding timestamp to cover URLs
            if (target.kind === 'playlist') loadSavedPlaylists();
            else {
                // Update the specific poster image without full reload (escape path for selector)
                const selPath = target.key.replace(/\\/g, '\\\\').replace(/"/g, '\\"');
                document.querySelectorAll(`.video-poster[data-path="${selPath}"] .poster-image`).forEach(img => {
                    img.src = `${data.cover}&t=${Date.now()}`;
                    img.style.display = 'block';
                });
                loadVideoCollections();
            }
        } else {
            addBotMessage(`⚠️ ${data.error || 'No se pudo guardar.'}`);
        }
    };
    reader.readAsDataURL(file);
});

async function loadSavedPlaylists() {
    try {
        const res = await fetch('/api/media/playlists');
        const data = await res.json();
        renderPlaylistSaved(data.playlists || []);
    } catch (e) {
        document.getElementById('playlist-saved').innerHTML = '<div class="loading">Error cargando playlists</div>';
    }
}

document.getElementById('pl-new').addEventListener('click', async () => {
    const name = prompt('Nombre de la nueva playlist:');
    if (!name || !name.trim()) return;
    const res = await fetch('/api/media/playlists', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ name: name.trim(), items: [] }),
    });
    const data = await res.json();
    if (data.ok) {
        addBotMessage(`🎼 Playlist "${name.trim()}" creada (0 temas).`);
        loadSavedPlaylists();
    } else {
        addBotMessage(`⚠️ ${data.error || 'No se pudo crear la playlist.'}`);
    }
});

function renderMusicLibrary() {
    const box = document.getElementById('music-files');
    const count = document.getElementById('canciones-count');
    if (count) count.textContent = `${musicLibrary.length} tema${musicLibrary.length === 1 ? '' : 's'}`;
    if (!musicLibrary.length) {
        box.innerHTML = '<div class="loading">Tu lista está vacía. Añade canciones con "📥 Canciones" desde la vista Escanear.</div>';
        return;
    }
    box.innerHTML = musicLibrary.map((f, i) => `
        <div class="media-item">
            <div class="tthumb-wrap">${coverThumb(f.path)}</div>
            <span class="mname" title="${escapeHtml(f.path)}">${escapeHtml(f.name)}</span>
            <button class="madd" data-action="play" data-index="${i}" title="Reproducir">▶</button>
            <button class="madd" data-action="queue" data-index="${i}" title="Añadir a la playlist">➕ Playlist</button>
            <button class="mrem" data-action="remove" data-index="${i}" title="Quitar de la lista">✕</button>
        </div>
    `).join('');
    box.querySelectorAll('.madd, .mrem').forEach(btn => {
        btn.addEventListener('click', () => {
            const f = musicLibrary[btn.dataset.index];
            const action = btn.dataset.action;
            if (action === 'play') {
                playlist = [f];
                playTrack(0);
                addBotMessage(`▶ Reproduciendo "${f.name}".`);
            } else if (action === 'queue') {
                playlist.push({ ...f });
                renderPlaylistTracks();
                addBotMessage(`➕ "${f.name}" añadida a la playlist (${playlist.length} temas).`);
            } else if (action === 'remove') {
                musicLibrary.splice(btn.dataset.index, 1);
                saveMusicLibrary();
                renderMusicLibrary();
                addBotMessage(`➖ "${f.name}" quitada de tu lista.`);
            }
        });
    });
}

function renderScanResults() {
    const box = document.getElementById('scan-results');
    const count = document.getElementById('scan-count');
    if (!lastScanFiles || !lastScanFiles.length) {
        if (count) count.textContent = '';
        return;
    }
    if (count) count.textContent = `${lastScanFiles.length} canción${lastScanFiles.length === 1 ? '' : 'es'}`;
    const added = new Set(musicLibrary.map(f => f.path));
    const inLib = (p) => added.has(p);
    box.innerHTML = lastScanFiles.map(f => `
        <div class="media-item">
            <div class="tthumb-wrap">${coverThumb(f.path)}</div>
            <span class="mname" title="${escapeHtml(f.path)}">${escapeHtml(f.name)}</span>
            <span class="mtime">${fmtSize(f.size)}</span>
            <button class="madd" data-path="${escapeHtml(f.path)}" data-name="${escapeHtml(f.name)}" title="Añadir a la cola de reproducción">➕ Playlist</button>
            <button class="mlib${inLib(f.path) ? ' added' : ''}" data-path="${escapeHtml(f.path)}" data-name="${escapeHtml(f.name)}" ${inLib(f.path) ? 'disabled' : ''} title="Guardar en tu lista de canciones">${inLib(f.path) ? '✓ En lista' : '📥 Canciones'}</button>
        </div>
    `).join('');
    box.querySelectorAll('.madd').forEach(btn => {
        btn.addEventListener('click', () => {
            playlist.push({ name: btn.dataset.name, path: btn.dataset.path, size: 0 });
            renderPlaylistTracks();
            addBotMessage(`➕ "${btn.dataset.name}" añadida a la playlist (${playlist.length} temas).`);
        });
    });
    box.querySelectorAll('.mlib:not(:disabled)').forEach(btn => {
        btn.addEventListener('click', () => {
            const name = btn.dataset.name;
            const path = btn.dataset.path;
            if (!musicLibrary.some(f => f.path === path)) {
                musicLibrary.push({ name, path, size: 0 });
                saveMusicLibrary();
                renderMusicLibrary();
                renderScanResults();
                addBotMessage(`📥 "${name}" guardada en tu lista de canciones (${musicLibrary.length} temas).`);
            }
        });
    });
}

async function initMusicTab() {
    renderPlaylistTracks();
    loadSavedPlaylists();
    renderMusicLibrary();
}

document.getElementById('music-scan').addEventListener('click', async () => {
    const box = document.getElementById('scan-results');
    box.innerHTML = '<div class="loading">Buscando música en tu PC...</div>';
    try {
        const res = await fetch('/api/media/music');
        const data = await res.json();
        lastScanFiles = data.files || [];
        if (lastScanFiles.length) {
            renderScanResults();
            addBotMessage(`📂 Encontré ${lastScanFiles.length} canciones. Usa "➕ Playlist" para la cola o "📥 Canciones" para tu lista.`);
        } else {
            lastScanFiles = [];
            box.innerHTML = '<div class="loading">No encontré canciones en Music/Desktop/Downloads. Explora una carpeta manualmente.</div>';
            addBotMessage('📂 No encontré canciones en Music/Desktop/Downloads. Puedes explorar una carpeta manualmente.');
        }
    } catch (e) {
        lastScanFiles = [];
        box.innerHTML = '<div class="loading">Error escaneando.</div>';
    }
});

document.getElementById('music-browse').addEventListener('click', async () => {
    const path = document.getElementById('music-path').value.trim();
    if (!path) return;
    const box = document.getElementById('scan-results');
    box.innerHTML = '<div class="loading">Explorando carpeta...</div>';
    try {
        const res = await fetch('/api/media/browse', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ path }),
        });
        const data = await res.json();
        if (data.ok) {
            lastScanFiles = data.audio || [];
            if (lastScanFiles.length) {
                renderScanResults();
            } else {
                lastScanFiles = [];
                box.innerHTML = `<div class="loading">Sin archivos de audio en "${escapeHtml(path)}".</div>`;
            }
        } else {
            lastScanFiles = [];
            box.innerHTML = `<div class="loading">Error: ${escapeHtml(data.error)}</div>`;
        }
    } catch (e) {
        lastScanFiles = [];
        box.innerHTML = '<div class="loading">Error explorando.</div>';
    }
});

document.getElementById('playlist-save').addEventListener('click', async () => {
    const name = playlistNameInput.value.trim();
    if (!name) { addBotMessage('⚠️ Pon un nombre a la playlist antes de guardarla.'); return; }
    if (!playlist.length) { addBotMessage('⚠️ La playlist está vacía.'); return; }
    const res = await fetch('/api/media/playlists', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ name, items: playlist }),
    });
    const data = await res.json();
    addBotMessage(`💾 Playlist "${data.name}" guardada con ${data.count} temas.`);
    activePlaylistName = data.name;
    playlistNameInput.value = '';
    renderPlaylistTracks();
    loadSavedPlaylists();
});

document.getElementById('playlist-clear').addEventListener('click', async () => {
    playlist = [];
    currentTrackIndex = -1;
    audioPlayer.pause();
    audioPlayer.removeAttribute('src');
    setNowPlaying('Ninguna canción cargada');
    updateCover();
    if (heroControls) heroControls.classList.add('hidden');
    renderPlaylistTracks();
    activePlaylistName = '';
    updateActivePlaylist();
    addBotMessage('🗑️ Playlist actual vaciada (la reproducción se detuvo).');
    loadSavedPlaylists();
});

document.getElementById('library-clear').addEventListener('click', () => {
    musicLibrary = [];
    saveMusicLibrary();
    renderMusicLibrary();
    renderScanResults();
    addBotMessage('🗑️ Lista de canciones vaciada.');
});

// ============ VÍDEO (Netflix-style) ============
let videoCollections = [];
let currentPlaying = null;
let currentEpisodeIndex = 0;
let episodesList = [];

const videoPlayer = document.getElementById('video-player');
const videoFolderName = document.getElementById('video-folder-name');
const videoFolderPath = document.getElementById('video-folder-path');
const videoFolderKind = document.getElementById('video-folder-kind');

const playerModal = document.getElementById('video-player-modal');
const playerVideo = document.getElementById('video-player');
const playerTitle = document.getElementById('player-title');
const playerProgress = document.getElementById('player-progress');
const playerCurrent = document.getElementById('player-current');
const playerTotal = document.getElementById('player-total');
const playerPlayBtn = document.getElementById('player-play');
const playerPrevEp = document.getElementById('player-prev-ep');
const playerNextEp = document.getElementById('player-next-ep');
const playerFullscreen = document.getElementById('player-fullscreen');
const episodeSelector = document.getElementById('episode-selector');
const episodeList = document.getElementById('episode-list');

async function loadVideoCollections() {
    try {
        const res = await fetch('/api/media/videos');
        const data = await res.json();
        videoCollections = data.collections || [];
        renderVideoSections();
    } catch (e) {
        console.error('Error loading videos:', e);
    }
}

let allMovies = [];
let allSeries = [];

function getCustomOrder(gridId) {
    const key = gridId === 'movies-grid' ? 'deimos_movie_order' : 'deimos_series_order';
    try {
        const arr = JSON.parse(localStorage.getItem(key) || '[]');
        return Array.isArray(arr) ? arr : [];
    } catch (e) {
        return [];
    }
}

function saveCustomOrder(gridId, items) {
    const key = gridId === 'movies-grid' ? 'deimos_movie_order' : 'deimos_series_order';
    const paths = items.map(it => it.path).filter(Boolean);
    localStorage.setItem(key, JSON.stringify(paths));
}

function seedCustomOrder(gridId) {
    if (getCustomOrder(gridId).length) return;
    const items = gridId === 'movies-grid' ? allMovies : allSeries;
    saveCustomOrder(gridId, items);
}

function renderVideoSections() {
    // Separate movies and series
    const movies = [];
    const series = [];
    
    videoCollections.forEach(col => {
        if (!col.exists || !col.items.length) return;
        col.items.forEach(item => {
            const enriched = { ...item, collectionId: col.id, collectionName: col.name, kind: col.kind };
            if (col.kind === 'peliculas') movies.push(enriched);
            else series.push(enriched);
        });
    });

    allMovies = movies;
    allSeries = series;
    applyVideoFilter('movies-grid', 'movie');
    applyVideoFilter('series-grid', 'series');
    renderCollectionsList();
}

function applyVideoFilter(gridId, type) {
    const items = gridId === 'movies-grid' ? allMovies : allSeries;
    const searchEl = document.querySelector(`.video-search[data-grid="${gridId}"]`);
    const sortEl = document.querySelector(`.video-sort[data-grid="${gridId}"]`);
    const q = (searchEl ? searchEl.value : '').trim().toLowerCase();
    const sort = sortEl ? sortEl.value : 'az';
    let list = items.filter(it =>
        !q || it.name.toLowerCase().includes(q) || (it.short_name || '').toLowerCase().includes(q)
    );
    if (sort === 'custom') {
        seedCustomOrder(gridId);
        const order = getCustomOrder(gridId);
        const rank = new Map(order.map((p, i) => [p, i]));
        let extraIdx = 0;
        list.sort((a, b) =>
            (rank.has(a.path) ? rank.get(a.path) : 1e9 + extraIdx++) -
            (rank.has(b.path) ? rank.get(b.path) : 0)
        );
    } else {
        list.sort((a, b) => {
            if (sort === 'za') return b.name.localeCompare(a.name, 'es');
            if (sort === 'big') return (b.size || 0) - (a.size || 0);
            if (sort === 'small') return (a.size || 0) - (b.size || 0);
            return a.name.localeCompare(b.name, 'es');
        });
    }
    renderGrid(gridId, list, type, sort === 'custom');
}

function bindVideoFilters() {
    document.querySelectorAll('.video-search, .video-sort').forEach(el => {
        const evt = el.classList.contains('video-search') ? 'input' : 'change';
        el.addEventListener(evt, () => {
            if (el.classList.contains('video-sort') && el.value === 'custom') {
                seedCustomOrder(el.dataset.grid);
            }
            applyVideoFilter(el.dataset.grid, el.dataset.grid === 'movies-grid' ? 'movie' : 'series');
        });
    });
}

function bindGridReorder() {
    ['movies-grid', 'series-grid'].forEach(gridId => {
        const grid = document.getElementById(gridId);
        if (!grid) return;
        let dragPath = null;
        grid.addEventListener('dragstart', (e) => {
            const sortEl = document.querySelector(`.video-sort[data-grid="${gridId}"]`);
            const tile = e.target.closest('.video-poster');
            if (!tile || (sortEl && sortEl.value !== 'custom')) {
                e.preventDefault();
                return;
            }
            dragPath = tile.dataset.path;
            e.dataTransfer.effectAllowed = 'move';
            e.dataTransfer.setData('text/plain', dragPath);
            tile.classList.add('dragging');
        });
        grid.addEventListener('dragexit', () => {
            grid.querySelectorAll('.video-poster').forEach(t => t.classList.remove('dragging'));
        });
        grid.addEventListener('dragend', () => {
            grid.querySelectorAll('.video-poster').forEach(t => t.classList.remove('dragging'));
            dragPath = null;
        });
        grid.addEventListener('dragover', (e) => {
            e.preventDefault();
            e.dataTransfer.dropEffect = 'move';
        });
        grid.addEventListener('drop', (e) => {
            e.preventDefault();
            if (!dragPath) return;
            const target = e.target.closest('.video-poster');
            if (!target) {
                dragPath = null;
                return;
            }
            const items = gridId === 'movies-grid' ? allMovies : allSeries;
            const from = items.findIndex(i => i.path === dragPath);
            const to = items.findIndex(i => i.path === target.dataset.path);
            dragPath = null;
            if (from === -1 || to === -1 || from === to) return;
            const arr = items.slice();
            const [moved] = arr.splice(from, 1);
            arr.splice(to, 0, moved);
            if (gridId === 'movies-grid') allMovies = arr; else allSeries = arr;
            saveCustomOrder(gridId, arr);
            applyVideoFilter(gridId, gridId === 'movies-grid' ? 'movie' : 'series');
        });
    });
}

function renderGrid(gridId, items, type, custom = false) {
    const grid = document.getElementById(gridId);
    if (!items.length) {
        grid.innerHTML = `<div class="loading" style="grid-column: 1/-1; text-align: center; padding: 60px; color: #888;">No hay ${type === 'movie' ? 'películas' : 'series'} en tu biblioteca</div>`;
        return;
    }
    
    grid.innerHTML = items.map((item, index) => {
        // Always try cover first; if no cover exists, image will just be removed (no frame fallback)
        // Cache-bust each render so a changed portada siempre se refresca.
        const coverSrc = `/media/cover?path=${encodeURIComponent(item.path)}&t=${Date.now()}`;
        
        return `
            <div class="video-poster ${custom ? 'draggable-item' : ''}" draggable="${custom ? 'true' : 'false'}" data-index="${index}" data-path="${escapeHtml(item.path)}" data-kind="${escapeHtml(item.kind)}" data-collection="${escapeHtml(item.collectionId)}" data-title="${escapeHtml(item.name)}" data-short="${escapeHtml(item.short_name)}">
                <div class="poster-image-wrapper">
                    <img class="poster-image" data-src="${coverSrc}" alt="${escapeHtml(item.short_name)}" loading="lazy"
                         onerror="this.onerror=null; this.style.display='none';">
                    <div class="poster-overlay">
                        <button class="poster-play-btn" data-action="play" title="Reproducir">▶</button>
                    </div>
                    <div class="poster-menu-btn" data-action="menu" title="Opciones">⋮</div>
                    <div class="poster-menu hidden">
                        <button data-action="cover">🖼️ Cambiar portada</button>
                        <button data-action="cover-del">🗑️ Quitar portada</button>
                        <button data-action="edit">✏️ Editar nombre</button>
                        <button data-action="delete" class="danger">🗑 Eliminar</button>
                    </div>
                </div>
                <div class="poster-info">
                    <h4 class="poster-title" title="${escapeHtml(item.name)}">${escapeHtml(item.short_name)}</h4>
                    <span class="poster-type">${item.kind === 'series' ? 'Serie' : 'Película'}</span>
                </div>
            </div>
        `;
    }).join('');

    // Lazy load images with IntersectionObserver
    const posterObserver = new IntersectionObserver((entries) => {
        entries.forEach(entry => {
            if (entry.isIntersecting) {
                const img = entry.target;
                if (img.dataset.src && !img.src) {
                    img.src = img.dataset.src;
                }
                posterObserver.unobserve(img);
            }
        });
    }, { rootMargin: '100px' });

    grid.querySelectorAll('.poster-image[data-src]').forEach(img => {
        posterObserver.observe(img);
    });

    // Add click handlers
    grid.querySelectorAll('.video-poster').forEach(poster => {
        const menuBtn = poster.querySelector('[data-action="menu"]');
        const coverBtn = poster.querySelector('[data-action="cover"]');
        const menu = poster.querySelector('.poster-menu');
        
        // Toggle menu
        menuBtn.addEventListener('click', (e) => {
            e.stopPropagation();
            document.querySelectorAll('.poster-menu').forEach(m => m.classList.add('hidden'));
            menu.classList.toggle('hidden');
        });
        
        // Cover button (both on poster and in menu)
        const handleCoverClick = (e) => {
            e.stopPropagation();
            const path = poster.dataset.path;
            pendingCoverFor = { kind: 'video', key: path };
            document.getElementById('cover-target-file').click();
            menu.classList.add('hidden');
        };
        
        coverBtn.addEventListener('click', handleCoverClick);
        menu.querySelector('[data-action="cover"]').addEventListener('click', handleCoverClick);

        // Delete cover (menu option)
        menu.querySelector('[data-action="cover-del"]').addEventListener('click', async (e) => {
            e.stopPropagation();
            menu.classList.add('hidden');
            const path = poster.dataset.path;
            if (!confirm('¿Quitar la portada personalizada de este vídeo?')) return;
            const res = await fetch('/api/media/cover/delete', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ path }),
            });
            const data = await res.json();
            if (data && data.ok) {
                addBotMessage(data.removed ? '🗑️ Portada eliminada.' : 'ℹ️ Ese vídeo aún no tenía portada personalizada.');
            } else {
                addBotMessage('⚠️ No se pudo eliminar la portada.');
            }
            loadVideoCollections();
        });
        
        // Play button
        poster.querySelector('[data-action="play"]').addEventListener('click', (e) => {
            e.stopPropagation();
            openPlayer(poster);
        });
        
        // Click on poster image/title also plays
        poster.querySelector('.poster-image-wrapper').addEventListener('click', (e) => {
            if (!e.target.closest('[data-action]')) {
                openPlayer(poster);
            }
        });
        
        // Menu options
        menu.querySelector('[data-action="cover"]').addEventListener('click', (e) => {
            e.stopPropagation();
            const path = poster.dataset.path;
            pendingCoverFor = { kind: 'video', key: path };
            document.getElementById('cover-target-file').click();
            menu.classList.add('hidden');
        });
        
        menu.querySelector('[data-action="edit"]').addEventListener('click', async (e) => {
            e.stopPropagation();
            const path = poster.dataset.path;
            const newName = prompt('Nuevo nombre abreviado:', poster.querySelector('.poster-title').textContent.trim());
            if (newName && newName.trim()) {
                await fetch('/api/media/video/name', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({ path, name: newName.trim() }),
                });
                loadVideoCollections();
            }
            menu.classList.add('hidden');
        });
        
        menu.querySelector('[data-action="delete"]').addEventListener('click', async (e) => {
            e.stopPropagation();
            const path = poster.dataset.path;
            const name = poster.querySelector('.poster-title').textContent;
            if (confirm(`¿Eliminar "${name}" de la biblioteca?`)) {
                await fetch('/api/media/video/delete', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({ path }),
                });
                loadVideoCollections();
            }
        });
    });
}

function renderCollectionsList() {
    const list = document.getElementById('video-collections-list');
    if (!videoCollections.length) {
        list.innerHTML = '<div class="loading">No hay carpetas configuradas</div>';
        return;
    }
    list.innerHTML = videoCollections.map(col => `
        <div class="collection-item">
            <div class="collection-info">
                <div class="collection-name">${col.kind === 'series' ? '📺 ' : '🎬 '}${escapeHtml(col.name)}</div>
                <div class="collection-meta">${col.items.length} archivos · ${col.exists ? '✓ Disponible' : '✗ Carpeta no encontrada'}</div>
            </div>
            <div class="collection-actions">
                ${col.saved ? `<button class="secondary-btn small" onclick="deleteCollection('${escapeHtml(col.id)}')">🗑 Eliminar</button>` : ''}
            </div>
        </div>
    `).join('');
}

async function openPlayer(card) {
    const path = card.dataset.path;
    const kind = card.dataset.kind;
    const collectionId = card.dataset.collection;
    
    const collection = videoCollections.find(c => c.id === collectionId);
    if (!collection) return;
    
    episodesList = collection.items.map(item => ({
        path: item.path,
        name: item.name,
        short_name: item.short_name,
        playable_web: item.playable_web
    }));
    
    currentPlaying = { path, kind, collectionId, collection };
    currentEpisodeIndex = episodesList.findIndex(ep => ep.path === path);
    if (currentEpisodeIndex === -1) currentEpisodeIndex = 0;
    
    // Open player modal
    playerModal.classList.remove('hidden');
    loadEpisode(currentEpisodeIndex);
}

async function loadEpisode(index) {
    if (index < 0 || index >= episodesList.length) return;
    
    currentEpisodeIndex = index;
    const episode = episodesList[index];
    
    // Update player title
    playerTitle.textContent = episode.short_name;
    
    // Build episode list
    renderEpisodeList();
    
    // Load video
    const src = episode.playable_web 
        ? `/media/file?path=${encodeURIComponent(episode.path)}`
        : `/media/stream?path=${encodeURIComponent(episode.path)}`;
    
    playerVideo.src = src;
    playerVideo.load();
    
    // Update prev/next buttons
    playerPrevEp.disabled = index === 0;
    playerNextEp.disabled = index === episodesList.length - 1;
    
    // Try to play
    try {
        await playerVideo.play();
        playerPlayBtn.textContent = '⏸';
    } catch (e) {
        playerPlayBtn.textContent = '▶';
    }
}

function renderEpisodeList() {
    episodeList.innerHTML = episodesList.map((ep, i) => `
        <div class="episode-item ${i === currentEpisodeIndex ? 'playing' : ''}" data-index="${i}">
            <div class="episode-num">${i + 1}</div>
            <div class="episode-info">
                <div class="episode-title">${escapeHtml(ep.short_name)}</div>
                <div class="episode-meta">${ep.playable_web ? 'Reproducción directa' : 'Requiere conversión'}</div>
            </div>
        </div>
    `).join('');
    
    episodeList.querySelectorAll('.episode-item').forEach(item => {
        item.addEventListener('click', () => {
            loadEpisode(parseInt(item.dataset.index));
            toggleEpisodeSelector(false);
        });
    });
}

function toggleEpisodeSelector(forceClose = null) {
    const isOpen = episodeSelector.classList.contains('open');
    const shouldOpen = forceClose === null ? !isOpen : !forceClose;
    
    if (shouldOpen) {
        episodeSelector.classList.add('open');
    } else {
        episodeSelector.classList.remove('open');
    }
}

// Player event handlers
playerVideo.addEventListener('loadedmetadata', () => {
    const dur = playerVideo.duration;
    if (dur && isFinite(dur)) {
        playerTotal.textContent = fmtTime(dur);
    }
});

playerVideo.addEventListener('timeupdate', () => {
    if (!playerVideo.duration) return;
    const pct = (playerVideo.currentTime / playerVideo.duration) * 100;
    playerProgress.value = pct;
    playerCurrent.textContent = fmtTime(playerVideo.currentTime);
});

playerVideo.addEventListener('ended', () => {
    // Auto-play next episode for series
    if (currentPlaying?.kind === 'series' && currentEpisodeIndex < episodesList.length - 1) {
        loadEpisode(currentEpisodeIndex + 1);
    } else {
        playerPlayBtn.textContent = '▶';
    }
});

playerVideo.addEventListener('play', () => {
    playerPlayBtn.textContent = '⏸';
});

playerVideo.addEventListener('pause', () => {
    playerPlayBtn.textContent = '▶';
});

playerVideo.addEventListener('error', () => {
    addBotMessage('⚠️ Error reproduciendo el vídeo. Formato no compatible.');
});

playerProgress.addEventListener('input', (e) => {
    if (!playerVideo.duration) return;
    playerVideo.currentTime = (e.target.value / 100) * playerVideo.duration;
});

playerPlayBtn.addEventListener('click', () => {
    if (playerVideo.paused) playerVideo.play();
    else playerVideo.pause();
});

playerPrevEp.addEventListener('click', () => {
    if (currentEpisodeIndex > 0) loadEpisode(currentEpisodeIndex - 1);
});

playerNextEp.addEventListener('click', () => {
    if (currentEpisodeIndex < episodesList.length - 1) loadEpisode(currentEpisodeIndex + 1);
});

playerFullscreen.addEventListener('click', () => {
    if (playerVideo.requestFullscreen) {
        playerVideo.requestFullscreen();
    }
});

document.getElementById('video-player-modal').querySelector('.modal-close').addEventListener('click', closePlayer);
document.getElementById('video-player-modal').querySelector('.modal-overlay').addEventListener('click', closePlayer);

const playerExternalBtn = document.getElementById('player-open-external');

playerExternalBtn.addEventListener('click', async () => {
    const ep = episodesList[currentEpisodeIndex];
    if (!ep) return;
    const original = playerExternalBtn.textContent;
    playerExternalBtn.disabled = true;
    playerExternalBtn.textContent = '⏳ Abriendo...';
    try {
        const res = await fetch('/api/media/open', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ path: ep.path }),
        });
        const data = await res.json();
        if (data.ok) {
            playerExternalBtn.textContent = '✓ Abierto en el reproductor del PC';
            playerVideo.pause();
        } else {
            playerExternalBtn.textContent = '▶ Reproduciendo aquí';
            try {
                await playerVideo.play();
            } catch (e2) {
                const src = ep.playable_web
                    ? `/media/file?path=${encodeURIComponent(ep.path)}`
                    : `/media/stream?path=${encodeURIComponent(ep.path)}`;
                playerVideo.src = src;
                playerVideo.load();
                try {
                    await playerVideo.play();
                    playerExternalBtn.textContent = '▶ Reproduciendo aquí';
                } catch (e3) {
                    playerExternalBtn.textContent = '✕ No se pudo reproducir';
                }
            }
        }
    } catch (e) {
        playerExternalBtn.textContent = '✕ No se pudo abrir';
    }
    setTimeout(() => {
        playerExternalBtn.textContent = original;
        playerExternalBtn.disabled = false;
    }, 4000);
});

function closePlayer() {
    playerModal.classList.add('hidden');
    playerVideo.pause();
    playerVideo.src = '';
    episodeSelector.classList.remove('open');
    currentPlaying = null;
    episodesList = [];
    currentEpisodeIndex = 0;
}

document.getElementById('video-folder-add').addEventListener('click', async () => {
    const name = videoFolderName.value.trim();
    const path = videoFolderPath.value.trim();
    if (!name || !path) {
        addBotMessage('⚠️ Pon nombre y ruta de la carpeta de vídeos.');
        return;
    }
    const res = await fetch('/api/media/collections', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ name, path, kind: videoFolderKind.value }),
    });
    const data = await res.json();
    if (data.ok) {
        addBotMessage(`📁 Colección "${name}" añadida.`);
        videoFolderName.value = '';
        videoFolderPath.value = '';
        loadVideoCollections();
    } else {
        addBotMessage(`⚠️ ${data.error || 'No se pudo añadir la colección.'}`);
    }
});

document.getElementById('video-folder-path').addEventListener('keydown', (e) => {
    if (e.key === 'Enter') document.getElementById('video-folder-add').click();
});

async function deleteCollection(id) {
    if (!confirm('¿Eliminar esta colección?')) return;
    const res = await fetch('/api/media/collections/delete', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ id }),
    });
    if (res.ok) loadVideoCollections();
}

// Close menus on click outside
document.addEventListener('click', () => {
    document.querySelectorAll('.video-item-menu').forEach(m => m.classList.add('hidden'));
    document.querySelectorAll('.poster-menu').forEach(m => m.classList.add('hidden'));
});

// ============ GALERÍA DE FOTOS Y VÍDEOS ============
const galContent = document.getElementById('gal-content');
const galBreadcrumb = document.getElementById('gal-breadcrumb');
const galLightbox = document.getElementById('gal-lightbox');
const galLbImg = document.getElementById('gal-lb-img');
const galLbVideo = document.getElementById('gal-lb-video');
const galLbName = document.getElementById('gal-lb-name');
const galLbCount = document.getElementById('gal-lb-count');
const galLbOpen = document.getElementById('gal-lb-open');
const galLbMsg = document.getElementById('gal-lb-msg');

let galPath = '';
let galItems = [];
let galIndex = -1;

function fmtGalDate(ts) {
    try {
        return new Date(ts * 1000).toLocaleDateString('es-ES', { day: 'numeric', month: 'short', year: 'numeric' });
    } catch (e) {
        return '';
    }
}

function initGalleryTab() {
    loadGallery();
}

async function loadGallery() {
    galContent.innerHTML = '<div class="loading">Cargando galería...</div>';
    try {
        const res = await fetch(`/api/gallery/browse?path=${encodeURIComponent(galPath)}`);
        const data = await res.json();
        if (!data.ok) throw new Error(data.error || 'Error');
        renderGallery(data);
    } catch (e) {
        galContent.innerHTML = `<div class="loading">Error cargando galería: ${escapeHtml(e.message)}</div>`;
    }
}

function galleryCrumb(name, path, isLast) {
    const cls = isLast ? 'gb-crumb gb-current' : 'gb-crumb';
    return `<button class="${cls}" data-path="${escapeHtml(path)}" title="${escapeHtml(name)}">${escapeHtml(name)}</button>`;
}

function renderGallery(data) {
    galItems = data.items || [];

    if (!data.path) {
        galBreadcrumb.innerHTML = '<span class="gb-crumb gb-current">Inicio</span>';
    } else {
        const sep = data.path.includes('\\') ? '\\' : '/';
        const segs = data.path.split(sep).filter(Boolean);
        let acc = '';
        if (/^[A-Za-z]:$/.test(segs[0] || '')) {
            acc = segs.shift() + '\\';
        }
        const crumbs = [];
        for (const s of segs) {
            acc += (acc && !acc.endsWith('\\')) ? '\\' + s : s;
            crumbs.push({ name: s, path: acc });
        }
        let crumb = `<button class="gb-crumb" data-path="">🏠</button><span class="gb-sep">/</span>`;
        crumbs.forEach((p, i) => {
            crumb += galleryCrumb(p.name, p.path, i === crumbs.length - 1);
            if (i < crumbs.length - 1) crumb += '<span class="gb-sep">/</span>';
        });
        galBreadcrumb.innerHTML = crumb;
    }

    galBreadcrumb.querySelectorAll('.gb-crumb').forEach(btn => {
        btn.addEventListener('click', () => {
            if (btn.classList.contains('gb-current')) return;
            galPath = btn.dataset.path;
            galLightbox.classList.add('hidden');
            loadGallery();
        });
    });

    let html = '';
    if (data.folders && data.folders.length) {
        html += `<div class="gal-section"><div class="gal-section-head">Carpetas</div><div class="gal-grid">${data.folders.map(f => `
            <div class="gal-tile gal-folder" data-path="${escapeHtml(f.path)}" data-name="${escapeHtml(f.name)}">
                <div class="gal-folder-icon">🗂️</div>
                <div class="gal-tile-caption">
                    <span class="gc-name">${escapeHtml(f.name)}</span>
                    ${f.count ? `<span class="gc-count">${f.count}</span>` : ''}
                </div>
            </div>`).join('')}</div></div>`;
    }

    if (data.items && data.items.length) {
        html += `<div class="gal-section"><div class="gal-section-head">${data.items.length} ${data.items.length === 1 ? 'elemento' : 'elementos'}</div><div class="gal-grid">${data.items.map((item, i) => `
            <div class="gal-tile gal-item" data-i="${i}">
                <div class="gal-type-badge">${item.type === 'video' ? '🎬' : '🖼️'}</div>
                ${item.type === 'video' ? '<div class="gal-video-badge">▶</div>' : ''}
                <div class="gal-thumb placeholder">${item.type === 'video' ? '🎬' : '🖼️'}</div>
                <img data-thumb="${escapeHtml(item.thumb)}" alt="${escapeHtml(item.name)}" loading="lazy">
                <div class="gal-tile-caption">
                    <span class="gc-name">${escapeHtml(item.stem)}</span>
                    <span class="gc-count">${item.type === 'video' ? '🎬' : '🖼️'}</span>
                </div>
            </div>`).join('')}</div></div>`;
    }

    if (!data.folders || !data.folders.length) {
        if (!data.items || !data.items.length) {
            html += data.path
                ? '<div class="gal-empty">Esta carpeta está vacía.</div>'
                : '<div class="gal-empty">Aquí van tus fotos y vídeos.<br>Usa <strong>➕ Carpeta</strong> para añadir carpetas o archivos sueltos de tu PC.</div>';
        }
    }

    galContent.innerHTML = html;

    galContent.querySelectorAll('.gal-folder').forEach(tile => {
        tile.addEventListener('click', () => {
            galPath = tile.dataset.path;
            galLightbox.classList.add('hidden');
            loadGallery();
        });
    });

    galContent.querySelectorAll('.gal-item').forEach(tile => {
        tile.addEventListener('click', () => {
            openGal(Number(tile.dataset.i));
        });
    });

    // Lazy load de miniaturas (se generan en el servidor al vuelo)
    const obs = new IntersectionObserver((entries) => {
        entries.forEach(entry => {
            if (entry.isIntersecting) {
                const img = entry.target;
                const src = img.dataset.thumb;
                if (src && !img.src) {
                    const ph = img.previousElementSibling;
                    img.onload = () => { if (ph) ph.remove(); };
                    img.onerror = () => { if (ph) ph.remove(); };
                    img.src = src;
                }
                obs.unobserve(img);
            }
        });
    }, { rootMargin: '300px' });
    galContent.querySelectorAll('.gal-item img[data-thumb]').forEach(img => obs.observe(img));
}

// ============ Visor (lightbox) con flechas ============
function openGal(index) {
    if (!galItems.length) return;
    galIndex = ((index % galItems.length) + galItems.length) % galItems.length;
    const item = galItems[galIndex];
    galLbName.textContent = item.name;
    galLbCount.textContent = `${galIndex + 1} / ${galItems.length}`;
    galLbOpen.href = `/media/file?path=${encodeURIComponent(item.path)}`;
    galLightbox.classList.remove('hidden');
    showGalMedia(item);
    preloadGalNeighbors();
}

function showGalMedia(item) {
    galLbVideo.pause();
    galLbVideo.removeAttribute('src');
    galLbVideo.load();
    galLbVideo.classList.add('hidden');
    galLbImg.classList.add('hidden');
    galLbMsg.classList.add('hidden');
    if (item.type === 'video') {
        galLbVideo.src = item.src;
        galLbVideo.classList.remove('hidden');
        galLbVideo.play().catch(() => {});
    } else {
        galLbImg.src = item.src;
        galLbImg.onload = () => galLbImg.classList.remove('hidden');
        galLbImg.onerror = () => {
            galLbMsg.textContent = 'No se pudo mostrar esta imagen en el navegador (formato no soportado).';
            galLbMsg.classList.remove('hidden');
        };
    }
}

function preloadGalNeighbors() {
    [galIndex - 1, galIndex + 1].forEach(i => {
        const item = galItems[((i % galItems.length) + galItems.length) % galItems.length];
        if (item && item.type === 'image') {
            const a = new Image();
            a.src = item.src;
        }
    });
}

function galPrev() {
    if (!galItems.length) return;
    openGal(galIndex - 1);
}

function galNext() {
    if (!galItems.length) return;
    openGal(galIndex + 1);
}

function closeGalLightbox() {
    galLightbox.classList.add('hidden');
    galLbVideo.pause();
    galLbVideo.removeAttribute('src');
    galLbVideo.load();
}

document.getElementById('gal-prev').addEventListener('click', galPrev);
document.getElementById('gal-next').addEventListener('click', galNext);

galLightbox.querySelectorAll('[data-gal-close]').forEach(el => {
    el.addEventListener('click', closeGalLightbox);
});

document.getElementById('gal-add-root').addEventListener('click', async () => {
    const path = prompt('Ruta de la carpeta que quieres añadir a la galería:');
    if (!path || !path.trim()) return;
    const res = await fetch('/api/gallery/roots', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ path: path.trim() }),
    });
    const data = await res.json();
    if (!data.ok) alert(data.error || 'No se pudo añadir la carpeta.');
    if (galPath === '') loadGallery();
});

document.addEventListener('keydown', (e) => {
    if (galLightbox.classList.contains('hidden')) return;
    if (e.key === 'ArrowLeft') { e.preventDefault(); galPrev(); }
    else if (e.key === 'ArrowRight') { e.preventDefault(); galNext(); }
    else if (e.key === 'Escape') { closeGalLightbox(); }
});

// ============ CALENDAR (Local) ============
let calendarDate = new Date();
let calendarEvents = JSON.parse(localStorage.getItem('deimos_calendar_events') || '{}');
let calendarNotes = JSON.parse(localStorage.getItem('deimos_calendar_notes') || '{}');
let selectedDay = null;
let noteColor = '#34d399';

const NOTE_COLORS = ['#f87171', '#fbbf24', '#34d399', '#22d3ee', '#60a5fa', '#c084fc', '#f472b6'];

function saveCalendarEvents() {
    localStorage.setItem('deimos_calendar_events', JSON.stringify(calendarEvents));
}

function saveCalendarNotes() {
    localStorage.setItem('deimos_calendar_notes', JSON.stringify(calendarNotes));
}

function getDayKey(date) {
    const y = date.getFullYear();
    const m = String(date.getMonth() + 1).padStart(2, '0');
    const d = String(date.getDate()).padStart(2, '0');
    return `${y}-${m}-${d}`;
}

// Selección de día (se registra una sola vez)
document.getElementById('calendar-grid').addEventListener('click', (e) => {
    const dayEl = e.target.closest('.cal-cell:not(.empty)');
    if (dayEl && dayEl.dataset.date) selectDay(dayEl.dataset.date);
});

async function initCalendarTab() {
    if (selectedDay === null) selectedDay = getDayKey(new Date());
    renderCalendar();
    renderNotes();
    bindCalNav();
    bindNoteAdd();
}

function bindCalNav() {
    document.getElementById('cal-prev').onclick = () => {
        calendarDate.setMonth(calendarDate.getMonth() - 1);
        renderCalendar();
    };
    document.getElementById('cal-next').onclick = () => {
        calendarDate.setMonth(calendarDate.getMonth() + 1);
        renderCalendar();
    };
    document.getElementById('cal-today').onclick = () => {
        calendarDate = new Date();
        renderCalendar();
    };
}

function renderCalendar() {
    const grid = document.getElementById('calendar-grid');
    const title = document.getElementById('cal-title');
    const year = calendarDate.getFullYear();
    const month = calendarDate.getMonth();
    title.textContent = calendarDate.toLocaleString('es-ES', { month: 'long', year: 'numeric' });

    const firstDay = new Date(year, month, 1);
    const lastDay = new Date(year, month + 1, 0);
    const startOffset = (firstDay.getDay() + 6) % 7; // la semana empieza en lunes
    const daysInMonth = lastDay.getDate();
    const todayKey = getDayKey(new Date());

    let html = '';
    for (let i = 0; i < startOffset; i++) {
        html += '<div class="cal-cell empty"></div>';
    }
    for (let day = 1; day <= daysInMonth; day++) {
        const key = getDayKey(new Date(year, month, day));
        const nEvents = (calendarEvents[key] || []).length;
        const notes = calendarNotes[key] || [];
        const isToday = key === todayKey;
        const isSelected = selectedDay === key;
        const dots = notes.slice(0, 3).map(n =>
            `<span class="cal-dot" style="background:${n.color || '#34d399'}" title="${escapeHtml(n.text)}"></span>`
        ).join('');
        let snippet = '';
        if (notes.length) {
            const firstText = notes[0].text || '';
            snippet = `<span class="cal-snippet" style="border-left-color:${notes[0].color || '#34d399'}">${escapeHtml(firstText.length > 18 ? firstText.slice(0, 18) + '…' : firstText)}${notes.length > 1 ? ` <em>+${notes.length - 1}</em>` : ''}</span>`;
        }
        html += `
            <div class="cal-cell${isToday ? ' today' : ''}${isSelected ? ' selected' : ''}" data-date="${key}">
                <span class="cal-num">${day}</span>
                ${notes.length ? `<div class="cal-dots-box"><div class="cal-dots">${dots}${notes.length > 3 ? `<span class="cal-more">+${notes.length - 3}</span>` : ''}</div>${snippet}</div>` : ''}
                <span class="cal-badges">
                    ${nEvents ? `<span class="cal-badge events" title="${nEvents} evento(s)">● ${nEvents}</span>` : ''}
                </span>
            </div>`;
    }
    const total = startOffset + daysInMonth;
    const padding = (7 - (total % 7)) % 7;
    for (let i = 0; i < padding; i++) {
        html += '<div class="cal-cell empty"></div>';
    }
    grid.innerHTML = html;
}

function selectDay(key) {
    selectedDay = key;
    renderCalendar();
    renderNotes();
}

function renderNotes() {
    const list = document.getElementById('notes-list');
    const dateEl = document.getElementById('notes-date');
    if (!selectedDay) {
        dateEl.textContent = '';
        list.innerHTML = '<div class="loading">Selecciona un día del calendario.</div>';
        return;
    }
    const d = new Date(selectedDay + 'T00:00:00');
    dateEl.textContent = d.toLocaleDateString('es-ES', { weekday: 'long', day: 'numeric', month: 'long' });
    const notes = calendarNotes[selectedDay] || [];
    if (!notes.length) {
        list.innerHTML = '<div class="loading">No hay notas para este día. Añade una con el campo de abajo.</div>';
        return;
    }
    list.innerHTML = notes.map((n, i) => `
        <div class="note-card" style="--note-color:${n.color}">
            <span class="note-dot" style="background:${n.color}"></span>
            ${n.time ? `<span class="note-time" title="Hora">⏰ ${escapeHtml(n.time)}</span>` : ''}
            <span class="note-text">${escapeHtml(n.text)}</span>
            <button class="note-bell${n.reminder ? ' active' : ''}" onclick="remindNote('${selectedDay}', ${i})" title="${n.reminder ? 'Recordatorio programado — pulsa para enviar ahora y desactivar' : 'Enviar recordatorio al PC y programarlo'}">${n.reminder ? '🔔' : '🔕'}</button>
            <button class="note-del" onclick="deleteNote('${selectedDay}', ${i})" title="Eliminar nota">✕</button>
        </div>`).join('');
}

function currentHHMM() {
    const d = new Date();
    return `${String(d.getHours()).padStart(2, '0')}:${String(d.getMinutes()).padStart(2, '0')}`;
}

function notifyReminder(title, body) {
    if (!('Notification' in window)) { addBotMessage('⚠️ Este navegador no soporta notificaciones de escritorio.'); return false; }
    const show = () => new Notification(title, { body, tag: 'deimos-calendar' });
    if (Notification.permission === 'granted') { show(); return true; }
    if (Notification.permission !== 'denied') {
        Notification.requestPermission().then(perm => {
            if (perm === 'granted') show();
            else addBotMessage('⚠️ Permiso de notificaciones denegado.');
        });
        return true;
    }
    addBotMessage('⚠️ Permiso de notificaciones denegado. Actívalo en la configuración del navegador.');
    return false;
}

function remindNote(key, index) {
    const notes = calendarNotes[key] || [];
    const n = notes[index];
    if (!n) return;
    n.reminder = !n.reminder;
    saveCalendarNotes();
    notifyReminder('🔔 Recordatorio Deimos', `${n.text}${n.time ? ' — ⏰ ' + n.time : ''}`);
    renderCalendar();
    renderNotes();
}

function checkScheduledReminders() {
    const todayKey = getDayKey(new Date());
    const cur = currentHHMM();
    const notes = calendarNotes[todayKey] || [];
    let changed = false;
    notes.forEach(n => {
        if (n.reminder && n.time && !n.notified && cur >= n.time) {
            n.notified = true;
            changed = true;
            notifyReminder('⏰ Recordatorio Deimos', `${n.text} — ⏰ ${n.time}`);
        }
    });
    if (changed) saveCalendarNotes();
}

function addNote() {
    if (!selectedDay) { addBotMessage('⚠️ Selecciona un día del calendario.'); return; }
    const input = document.getElementById('note-text');
    const text = input.value.trim();
    if (!text) { addBotMessage('⚠️ Escribe el texto de la nota.'); return; }
    const time = document.getElementById('note-time').value;
    const reminder = document.getElementById('note-remind').checked;
    const notes = calendarNotes[selectedDay] || [];
    notes.push({ text, color: noteColor, time: time || '', reminder: reminder, notified: false });
    calendarNotes[selectedDay] = notes;
    saveCalendarNotes();
    input.value = '';
    document.getElementById('note-time').value = '';
    document.getElementById('note-remind').checked = false;
    renderCalendar();
    renderNotes();
    if (reminder) notifyReminder('🔔 Recordatorio programado', `${text}${time ? ' — ⏰ ' + time : ''}`);
}

function deleteNote(key, index) {
    const notes = calendarNotes[key] || [];
    notes.splice(index, 1);
    if (notes.length === 0) delete calendarNotes[key];
    else calendarNotes[key] = notes;
    saveCalendarNotes();
    renderCalendar();
    renderNotes();
}

function bindNoteAdd() {
    const addBtn = document.getElementById('note-add');
    const input = document.getElementById('note-text');
    const colorsBox = document.getElementById('notes-colors');
    const custom = document.createElement('input');
    custom.type = 'color';
    custom.className = 'note-color note-custom';
    custom.value = noteColor;
    custom.title = 'Color personalizado';
    custom.addEventListener('input', () => {
        noteColor = custom.value;
        colorsBox.querySelectorAll('.note-color').forEach(b => b.classList.remove('active'));
        custom.classList.add('active');
    });
    colorsBox.innerHTML = NOTE_COLORS.map(c =>
        `<button class="note-color${c === noteColor ? ' active' : ''}" style="background:${c}" data-color="${c}" title="Elegir color"></button>`
    ).join('');
    colorsBox.appendChild(custom);
    colorsBox.querySelectorAll('.note-color').forEach(btn => {
        btn.onclick = () => {
            noteColor = btn.dataset.color;
            colorsBox.querySelectorAll('.note-color').forEach(b => b.classList.remove('active'));
            btn.classList.add('active');
            custom.value = noteColor;
        };
    });
    addBtn.onclick = addNote;
    input.onkeydown = (e) => {
        if (e.key === 'Enter') addNote();
    };
}

setInterval(checkScheduledReminders, 15000);
async function initApp() {
    await runLoadingSequence();
}

bindVideoFilters();
bindGridReorder();
initApp();

setInterval(initVoiceStatus, 15000);
setInterval(loadSystem, 10000);
setInterval(loadActiveProject, 15000);
