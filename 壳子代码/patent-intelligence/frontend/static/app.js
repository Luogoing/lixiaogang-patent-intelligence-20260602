let sessionId = null;

document.addEventListener('DOMContentLoaded', () => {
    newSession();
});

async function newSession() {
    try {
        const resp = await fetch('/session/new');
        const data = await resp.json();
        sessionId = data.session_id;
        document.getElementById('traceId').textContent = `Trace: ${sessionId}`;
        document.getElementById('chatContainer').innerHTML = `
            <div class="message assistant">
                <div class="message-content">
                    欢迎使用专利情报工具！请告诉我您的专利情报需求。例如：
                    <ul>
                        <li>"我想了解储氢气瓶领域的最新专利"</li>
                        <li>"帮我查一下AI芯片的竞争格局"</li>
                        <li>"有没有关于新能源电池的技术空白？"</li>
                    </ul>
                </div>
            </div>
        `;
    } catch (e) {
        console.error('Failed to create session:', e);
    }
}

async function sendMessage() {
    const input = document.getElementById('userInput');
    const msg = input.value.trim();
    if (!msg || !sessionId) return;

    input.value = '';
    appendMessage('user', msg);

    const sendBtn = document.getElementById('sendBtn');
    sendBtn.disabled = true;

    // Show typing indicator
    const typing = document.createElement('div');
    typing.className = 'typing';
    typing.textContent = '正在分析';
    typing.id = 'typingIndicator';
    document.getElementById('chatContainer').appendChild(typing);
    scrollToBottom();

    try {
        const resp = await fetch('/api/chat', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ session_id: sessionId, message: msg }),
        });
        const data = await resp.json();

        // Remove typing indicator
        const ti = document.getElementById('typingIndicator');
        if (ti) ti.remove();

        appendMessage('assistant', data.reply);

        // Update trace if changed
        if (data.session_id) {
            sessionId = data.session_id;
            document.getElementById('traceId').textContent = `Trace: ${sessionId}`;
        }
    } catch (e) {
        const ti = document.getElementById('typingIndicator');
        if (ti) ti.remove();
        appendMessage('assistant', '抱歉，请求失败，请稍后再试。');
    }

    sendBtn.disabled = false;
    document.getElementById('userInput').focus();
}

function appendMessage(role, content) {
    const container = document.getElementById('chatContainer');
    const div = document.createElement('div');
    div.className = `message ${role}`;
    div.innerHTML = `<div class="message-content">${escapeHtml(content)}</div>`;
    container.appendChild(div);
    scrollToBottom();
}

function scrollToBottom() {
    const container = document.getElementById('chatContainer');
    container.scrollTop = container.scrollHeight;
}

function escapeHtml(text) {
    const div = document.createElement('div');
    div.textContent = text;
    return div.innerHTML;
}

function showRecords() {
    alert('服务记录功能开发中... 所有对话已保存到后端。');
}
