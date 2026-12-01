/* Conversa em turnos: o microfone fica fechado enquanto Ted prepara e fala a resposta. */
"use strict";

const tedChat = (() => {
  const chat = $("#ted-chat");
  if (!chat) return null;

  const Recognition = window.SpeechRecognition || window.webkitSpeechRecognition;
  const supported = Recognition && window.speechSynthesis && window.SpeechSynthesisUtterance;
  const toggle = $("#ted-toggle");
  const task = $("#ted-task");
  const feedback = $("#ted-feedback");
  const light = $(".ted-light", chat);
  let opened = false;
  let recognition = null;
  let turnRequest = null;
  let utterance = null;
  let speechStartTimer;
  let pendingReply = null;

  function render(state, message, action) {
    chat.dataset.state = state;
    $("#ted-status").textContent = message;
    $("#ted-toggle-label").textContent = action;
    toggle.disabled = !supported;
  }

  function pause(message = "Microfone em pausa") {
    const listener = recognition;
    recognition = null;
    listener?.abort();
    turnRequest?.abort();
    turnRequest = null;
    clearTimeout(speechStartTimer);
    if (utterance) {
      utterance = null;
      Speech.stop();
    }
    pendingReply = null;
    render("paused", message, "Ativar microfone");
  }

  function showNoSpeech() {
    render("no-speech", "Ted não ouviu nenhuma fala.", "Ativar microfone");
  }

  function listen() {
    if (!opened || document.hidden) return;
    if (!supported) {
      render("error", "A conversa por voz está indisponível neste navegador.", "Microfone indisponível");
      return;
    }
    const listener = new Recognition();
    let transcript = "";
    recognition = listener;
    listener.lang = "pt-BR";
    listener.continuous = false;
    listener.onaudiostart = () => {
      if (recognition === listener) render("listening", "Ted está ouvindo", "Pausar microfone");
    };
    listener.onresult = (event) => {
      transcript = Array.from(event.results)
        .filter((result) => result.isFinal).map((result) => result[0].transcript).join(" ").trim();
    };
    listener.onerror = ({ error }) => {
      if (recognition !== listener) return;
      recognition = null;
      if (error === "no-speech") return showNoSpeech();
      const messages = {
        "not-allowed": "Permita o microfone no navegador para conversar.",
        "service-not-allowed": "O navegador bloqueou o reconhecimento de voz.",
        "audio-capture": "Confira se o microfone está conectado.",
        network: "O reconhecimento de voz está sem conexão.",
      };
      render("paused", messages[error] || "Ted não conseguiu ouvir.", "Ativar microfone");
    };
    listener.onend = () => {
      if (recognition !== listener) return;
      recognition = null;
      if (!transcript) return showNoSpeech();
      if (transcript.length > 1000) return pause("Tente uma pergunta mais curta.");
      send(transcript);
    };
    render("starting", "Abrindo o microfone…", "Pausar microfone");
    try {
      listener.start();
    } catch {
      recognition = null;
      render("error", "Ted não conseguiu abrir o microfone.", "Tentar novamente");
    }
  }

  function speak(parts) {
    pendingReply = null;
    const [text, ...remaining] = parts;
    const speech = new SpeechSynthesisUtterance(text);
    utterance = speech;
    speech.lang = "pt-BR";
    const voices = speechSynthesis.getVoices();
    const portuguese = voices.find((voice) => voice.lang.toLowerCase() === "pt-br") ||
      voices.find((voice) => voice.lang.toLowerCase().startsWith("pt-"));
    if (portuguese) speech.voice = portuguese;
    speech.onstart = () => {
      if (utterance !== speech) return;
      clearTimeout(speechStartTimer);
      render("speaking", "Ted está falando", "Interromper");
    };
    speech.onboundary = () => {
      if (utterance !== speech) return;
      const pulse = light.getAnimations?.()[0];
      if (pulse) pulse.currentTime = 0;
    };
    speech.onend = () => {
      if (utterance !== speech) return;
      clearTimeout(speechStartTimer);
      utterance = null;
      if (remaining.length) speak(remaining);
      else listen();
    };
    function playbackFailed(error) {
      if (utterance !== speech) return;
      clearTimeout(speechStartTimer);
      utterance = null;
      Speech.stop();
      if (["synthesis-unavailable", "language-unavailable", "voice-unavailable", "audio-hardware"].includes(error)) {
        render("error", "A voz do Ted está indisponível neste dispositivo.", "Ativar microfone");
        return;
      }
      pendingReply = parts;
      render("error", "A resposta em voz está pronta.", "Ouvir resposta");
    }
    speech.onerror = (event) => playbackFailed(event.error);
    render("thinking", "Preparando a resposta em voz…", "Interromper");
    // Alguns navegadores exigem um toque para iniciar a voz e não emitem erro.
    speechStartTimer = setTimeout(playbackFailed, 4000);
    speechSynthesis.speak(speech);
  }

  async function send(transcript) {
    const request = new AbortController();
    turnRequest = request;
    render("thinking", "Ted está preparando a resposta…", "Interromper");
    try {
      const result = await api("/api/ted/", { method: "POST", body: { transcript }, signal: request.signal });
      if (turnRequest !== request) return;
      feedback.replaceChildren(feedbackControls(result.log_id));
      if (task) {
        task.dataset.missionId = result.mission_id || "";
        task.classList.toggle("hidden", !result.mission_id);
      }
      // Trechos curtos evitam o limite de duração de algumas vozes do navegador.
      const parts = result.reply.match(/\S.{0,159}(?=\s|$)|\S{1,160}/gu);
      speak(parts);
    } catch (error) {
      if (turnRequest === request) render("error", error.message, "Ativar microfone");
    } finally {
      if (turnRequest === request) turnRequest = null;
    }
  }

  function open() {
    if (opened) return;
    opened = true;
    Speech.stop();
    listen();
  }

  function close() {
    opened = false;
    pause();
    feedback.replaceChildren();
    task?.classList.add("hidden");
  }

  toggle.addEventListener("click", () => {
    if (recognition || turnRequest || utterance) pause();
    else if (pendingReply) speak(pendingReply);
    else listen();
  });
  document.addEventListener("visibilitychange", () => {
    if (document.hidden && opened) pause();
  });
  window.addEventListener("pagehide", () => {
    if (opened) pause();
  });
  if (chat.hasAttribute("data-autostart")) open();
  return { open, close };
})();
