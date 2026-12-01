/* Prontifa — utilidades compartilhadas entre painel e app do vendedor. */
"use strict";

const $ = (sel, root = document) => root.querySelector(sel);
const $$ = (sel, root = document) => Array.from(root.querySelectorAll(sel));

function esc(value) {
  return String(value ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}

function csrfToken() {
  const match = document.cookie.match(/(?:^|;\s*)csrftoken=([^;]+)/);
  return match ? decodeURIComponent(match[1]) : "";
}

async function api(path, { method = "GET", body } = {}) {
  const isForm = body instanceof FormData;
  const response = await fetch(path, {
    method,
    credentials: "same-origin",
    headers: { ...(isForm ? {} : { "Content-Type": "application/json" }), "X-CSRFToken": csrfToken() },
    body: isForm || body === undefined ? body : JSON.stringify(body),
  });
  if (response.status === 401) {
    window.location.href = window.PRONTIFA?.pairingUrl || "/entrar/";
    throw new Error("Sessão expirada.");
  }
  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    const error = new Error(data.error || "Falha na comunicação. Tente novamente.");
    error.status = response.status;
    throw error;
  }
  return data;
}

let toastTimer;
function toast(message, isError = false) {
  let el = $(".toast");
  if (!el) {
    el = document.createElement("div");
    el.className = "toast";
    el.setAttribute("role", "status");
    document.body.appendChild(el);
  }
  el.textContent = message;
  el.classList.toggle("error", isError);
  el.classList.remove("hidden");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => el.classList.add("hidden"), 3800);
}

function hhmm(iso) {
  return iso ? new Date(iso).toLocaleTimeString("pt-BR", { hour: "2-digit", minute: "2-digit" }) : "—";
}

function dayTime(iso) {
  if (!iso) return "—";
  const d = new Date(iso);
  const today = new Date().toDateString() === d.toDateString();
  return today ? hhmm(iso) : d.toLocaleDateString("pt-BR", { day: "2-digit", month: "2-digit" }) + " " + hhmm(iso);
}

function duration(seconds) {
  if (seconds === null || seconds === undefined) return "—";
  if (seconds < 60) return `${seconds}s`;
  const m = Math.floor(seconds / 60);
  if (m < 60) return `${m}min ${seconds % 60 ? (seconds % 60) + "s" : ""}`.trim();
  return `${Math.floor(m / 60)}h ${m % 60}min`;
}

function isLate(m) {
  return m.due_at && !["completed", "cancelled"].includes(m.status) && new Date(m.due_at) < new Date();
}

function uuid() {
  if (crypto.randomUUID) return crypto.randomUUID();
  return "k" + Date.now().toString(36) + Math.random().toString(36).slice(2);
}

/* Polling com pausa quando a aba está oculta. O estado persistido no servidor é a fonte de verdade. */
function poll(fn, ms) {
  let timer;
  const tick = async () => {
    clearTimeout(timer);
    try { await fn(); } catch (e) { /* o chamador sinaliza a desconexão */ }
    timer = setTimeout(tick, document.hidden ? ms * 4 : ms);
  };
  document.addEventListener("visibilitychange", () => { if (!document.hidden) tick(); });
  tick();
  return tick;
}

/* Fala do assistente (TTS do navegador). O vendedor pode desligar no menu. */
const Speech = {
  get enabled() { return localStorage.getItem("prontifa.speech") !== "off"; },
  set enabled(v) { localStorage.setItem("prontifa.speech", v ? "on" : "off"); if (!v) this.stop(); },
  say(text) {
    if (!this.enabled || !("speechSynthesis" in window)) return;
    speechSynthesis.cancel();
    const u = new SpeechSynthesisUtterance(text);
    u.lang = "pt-BR";
    const voice = speechSynthesis.getVoices().find((v) => v.lang && v.lang.toLowerCase().startsWith("pt"));
    if (voice) u.voice = voice;
    u.rate = 1.05;
    speechSynthesis.speak(u);
  },
  stop() { if ("speechSynthesis" in window) speechSynthesis.cancel(); },
};

/* Pressionar para falar (PTT). Segure para gravar e solte para enviar; um toque curto alterna.
   Só escuta enquanto o usuário aciona. Nada de escuta contínua. Sem suporte, cai para texto. */
function setupPTT({ button, hint, idleHint, onFinal, fallbackInput }) {
  const Recognition = window.SpeechRecognition || window.webkitSpeechRecognition;
  if (!Recognition) {
    hint.innerHTML = "Voz indisponível neste navegador. <b>Use o campo de texto.</b>";
    button.addEventListener("click", () => fallbackInput && fallbackInput.focus());
    return;
  }
  let rec = null;
  let finalText = "";
  let pressedAt = 0;
  let listening = false;

  const start = () => {
    if (listening) return;
    Speech.stop();
    finalText = "";
    rec = new Recognition();
    rec.lang = "pt-BR";
    rec.interimResults = true;
    rec.continuous = true;
    rec.onresult = (event) => {
      let interim = "";
      finalText = "";
      for (const r of event.results) {
        if (r.isFinal) finalText += r[0].transcript;
        else interim += r[0].transcript;
      }
      hint.innerHTML = `<span class="interim">${esc((finalText + " " + interim).trim() || "Ouvindo…")}</span>`;
    };
    rec.onerror = (event) => {
      const msg = event.error === "not-allowed" ? "Permita o microfone para usar a voz." : "Não consegui ouvir. Tente de novo ou digite.";
      if (event.error !== "aborted" && event.error !== "no-speech") toast(msg, true);
    };
    rec.onend = () => {
      listening = false;
      button.classList.remove("listening");
      button.setAttribute("aria-pressed", "false");
      const text = finalText.trim();
      hint.innerHTML = idleHint;
      if (text) onFinal(text);
    };
    try {
      rec.start();
      listening = true;
      button.classList.add("listening");
      button.setAttribute("aria-pressed", "true");
      hint.innerHTML = '<span class="interim">Ouvindo… solte para enviar</span>';
      if (navigator.vibrate) navigator.vibrate(30);
    } catch (e) {
      listening = false;
    }
  };
  const stop = () => { if (rec && listening) rec.stop(); };

  button.addEventListener("pointerdown", (e) => {
    e.preventDefault();
    pressedAt = Date.now();
    if (listening) { stop(); pressedAt = 0; } else start();
  });
  button.addEventListener("pointerup", () => {
    if (pressedAt && Date.now() - pressedAt > 450) stop(); // segurou: solta e envia
    pressedAt = 0;                                          // toque curto: continua até o próximo toque
  });
  button.addEventListener("pointerleave", () => { if (pressedAt && Date.now() - pressedAt > 450) stop(); });
  button.addEventListener("keydown", (e) => {
    if ((e.key === " " || e.key === "Enter") && !e.repeat) { e.preventDefault(); listening ? stop() : start(); }
  });
  button.addEventListener("contextmenu", (e) => e.preventDefault());
  return () => {
    if (rec && listening) {
      finalText = "";
      rec.onresult = null;
      rec.abort();
    }
  };
}

/* Registro de acerto/falha de cada comando: base da métrica de voz (meta proposta ≥ 90%). */
function feedbackControls(logId) {
  const wrap = document.createElement("div");
  wrap.className = "feedback";
  wrap.innerHTML = '<span>Entendeu certo?</span><button type="button" data-v="1">Sim</button><button type="button" data-v="0">Não</button>';
  wrap.addEventListener("click", async (e) => {
    const b = e.target.closest("button");
    if (!b) return;
    try {
      await api(`/api/voice/${logId}/feedback/`, { method: "POST", body: { correct: b.dataset.v === "1" } });
      $$("button", wrap).forEach((x) => x.classList.toggle("on", x === b));
    } catch (err) { toast(err.message, true); }
  });
  return wrap;
}
