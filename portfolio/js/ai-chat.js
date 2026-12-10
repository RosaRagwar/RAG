const API_URL = document.querySelector('meta[name="api-base"]')?.content || "/api";

export function initializeAIChat() {
  const form = document.querySelector("#chatForm");
  const input = document.querySelector("#chatInput");
  const messages = document.querySelector("#chatMessages");
  if (!form || !input || !messages) return;

  const submit = form.querySelector('button[type="submit"]');
  let inFlight = false;

  form.addEventListener("submit", async event => {
    event.preventDefault();
    const message = input.value.trim();
    if (inFlight || !message || message.length > 2000) return;

    inFlight = true;
    input.value = "";
    input.disabled = true;
    if (submit) submit.disabled = true;
    addMessage("user", message);
    const loading = addMessage("assistant", "Thinking...");
    const controller = new AbortController();
    const timeout = setTimeout(() => controller.abort(), 45000);

    try {
      const response = await fetch(API_URL.replace(/\/$/, "") + "/chat", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ message }),
        signal: controller.signal
      });
      if (!response.ok) throw new Error("AI request failed");
      const data = await response.json();
      if (typeof data.response !== "string") throw new Error("Invalid AI response");
      loading.remove();
      const answer = addMessage("assistant", data.response);
      const sources = Array.isArray(data.sources)
        ? [...new Set(data.sources.map(item => item?.source).filter(value => typeof value === "string" && value.trim()))]
        : [];
      if (sources.length) {
        const element = document.createElement("div");
        element.className = "chat-sources";
        element.textContent = "Retrieved sources: " + sources.join(", ");
        answer.appendChild(element);
      }
    } catch {
      loading.remove();
      addMessage("assistant", "Sorry, the AI service is currently unavailable.");
    } finally {
      clearTimeout(timeout);
      inFlight = false;
      input.disabled = false;
      if (submit) submit.disabled = false;
      input.focus();
      messages.scrollTop = messages.scrollHeight;
    }
  });

  function addMessage(role, value) {
    const message = document.createElement("div");
    message.className = "chat-message " + role;
    const label = document.createElement("span");
    label.className = "chat-label";
    label.textContent = role === "user" ? "YOU" : "AI";
    const paragraph = document.createElement("p");
    paragraph.textContent = value;
    message.append(label, paragraph);
    messages.appendChild(message);
    messages.scrollTop = messages.scrollHeight;
    return message;
  }
}
