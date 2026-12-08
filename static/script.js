const messagesEl = document.getElementById("messages");
const form = document.getElementById("form");
const input = document.getElementById("input");
const sendBtn = document.getElementById("send");
const resetBtn = document.getElementById("reset");

let sessionId = null;

function addMessage(text, type) {
  const div = document.createElement("div");
  div.className = "msg " + type;
  div.textContent = text;
  messagesEl.appendChild(div);
  messagesEl.scrollTop = messagesEl.scrollHeight;
  return div;
}

function greet() {
  addMessage("Hello! I'm the Nova support assistant. How can I help you today?", "bot");
}

form.addEventListener("submit", async (e) => {
  e.preventDefault();
  const text = input.value.trim();
  if (!text) {
    addMessage("Please type a message before sending.", "error");
    return;
  }
  addMessage(text, "user");
  input.value = "";
  sendBtn.disabled = true;
  const typing = addMessage("Assistant is typing...", "bot typing");

  try {
    const res = await fetch("/api/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ message: text, session_id: sessionId }),
    });
    const data = await res.json();
    typing.remove();
    if (!res.ok) {
      addMessage(data.error || "Something went wrong.", "error");
    } else {
      sessionId = data.session_id;
      addMessage(data.reply, "bot");
    }
  } catch (err) {
    typing.remove();
    addMessage("Network error. Check your connection and try again.", "error");
  } finally {
    sendBtn.disabled = false;
    input.focus();
  }
});

resetBtn.addEventListener("click", async () => {
  if (sessionId) {
    await fetch("/api/reset", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ session_id: sessionId }),
    }).catch(() => {});
  }
  sessionId = null;
  messagesEl.innerHTML = "";
  greet();
});

greet();
