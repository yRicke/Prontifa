"use strict";

const recordApi = "/api/recordings/";
const Recognition = window.SpeechRecognition || window.webkitSpeechRecognition;
const recordStatus = $("#sim-rec-status");
const recordLink = $("#sim-recordings-link");
const recordStart = $("#sim-rec-start");
const recordStop = $("#sim-rec-stop");
const recordSave = $("#sim-rec-save");
const recordDiscard = $("#sim-rec-discard");
const recordText = $("#sim-rec-text");
let screen = "home";
let availabilityRequest;
let recordingReady = false;
let recognition;
let timer;
let durationSeconds = 0;
let saving = false;

function updateClock() {
  const now = new Date();
  $("#clock").textContent = now.toLocaleTimeString("pt-BR", { hour: "2-digit", minute: "2-digit" });
  $("#date").textContent = now.toLocaleDateString("pt-BR", { weekday: "short", day: "2-digit", month: "short" });
}
updateClock();
setInterval(updateClock, 10000);

function showRecording(part) {
  for (const view of ["idle", "live", "review"]) {
    $(`#sim-rec-${view}`).classList.toggle("hidden", view !== part);
  }
}

function updateRecordingButtons() {
  recordStart.disabled = !recordingReady || !Recognition || !!recognition || saving;
  recordSave.disabled = !recordingReady || saving || !recordText.value.trim();
  recordText.disabled = saving;
  recordDiscard.disabled = saving;
}

async function checkRecording() {
  const request = new AbortController();
  availabilityRequest = request;
  recordingReady = false;
  recordLink.classList.add("hidden");
  recordStatus.textContent = "Verificando integração…";
  updateRecordingButtons();
  try {
    const config = await api(recordApi, { signal: request.signal });
    if (request.signal.aborted) return;
    const sectionPath = config?.section_url;
    if (typeof sectionPath !== "string" || !sectionPath.startsWith("/") ||
        new URL(sectionPath, window.location.origin).origin !== window.location.origin) {
      throw new Error("A seção de gravações está indisponível.");
    }
    recordingReady = true;
    recordLink.href = sectionPath;
    recordLink.classList.remove("hidden");
    recordStatus.textContent = Recognition
      ? "Toque para transcrever sua fala."
      : "A transcrição de voz está indisponível neste navegador.";
  } catch (error) {
    if (!request.signal.aborted) recordStatus.textContent = error.message;
  } finally {
    if (availabilityRequest === request) {
      availabilityRequest = null;
      updateRecordingButtons();
    }
  }
}

function cancelCapture() {
  if (!recognition) return;
  const capture = recognition;
  recognition = null;
  clearInterval(timer);
  capture.abort();
  showRecording("idle");
  recordStatus.textContent = "Transcrição interrompida.";
  updateRecordingButtons();
}

document.addEventListener("click", (event) => {
  const button = event.target.closest("button[data-go]:enabled");
  if (!button) return;
  const next = button.dataset.go;
  if (screen === next) return;
  if (screen === "chat") tedChat.close();
  if (screen === "record") {
    availabilityRequest?.abort();
    cancelCapture();
  }
  screen = next;
  $$(".screen").forEach((panel) => panel.classList.toggle("active", panel.dataset.screen === screen));
  $("#face").scrollTop = 0;
  window.scrollTo(0, 0);
  if (screen === "chat") tedChat.open();
  if (screen === "record") checkRecording();
});

recordStart.addEventListener("click", () => {
  if (!recordingReady || !Recognition || recognition) return;
  const capture = new Recognition();
  let startedAt;
  let transcript = "";
  let captureError = "";
  recognition = capture;
  capture.lang = "pt-BR";
  capture.continuous = true;
  capture.interimResults = true;
  Speech.stop();
  updateRecordingButtons();
  capture.onaudiostart = () => {
    if (recognition !== capture) return;
    startedAt = Date.now();
    recordStatus.textContent = "";
    $("#sim-rec-timer").textContent = "00:00";
    $("#sim-rec-preview").textContent = "";
    showRecording("live");
    timer = setInterval(() => {
      const elapsed = Math.min(480, Math.floor((Date.now() - startedAt) / 1000));
      $("#sim-rec-timer").textContent = `${String(Math.floor(elapsed / 60)).padStart(2, "0")}:${String(elapsed % 60).padStart(2, "0")}`;
      if (elapsed === 480) recordStop.click();
    }, 1000);
  };
  capture.onresult = ({ results }) => {
    if (recognition !== capture) return;
    const segments = Array.from(results);
    transcript = segments.filter((result) => result.isFinal).map((result) => result[0].transcript.trim()).join(" ");
    $("#sim-rec-preview").textContent = segments.map((result) => result[0].transcript.trim()).join(" ").slice(-300);
  };
  capture.onerror = ({ error }) => {
    captureError = error === "not-allowed" ? "Permita o uso do microfone no navegador." :
      error === "no-speech" ? "Nenhuma fala foi transcrita." : "A transcrição foi interrompida pelo navegador.";
  };
  capture.onend = () => {
    if (recognition !== capture) return;
    recognition = null;
    clearInterval(timer);
    durationSeconds = startedAt ? Math.min(480, Math.round((Date.now() - startedAt) / 1000)) : 0;
    recordText.value = transcript.trim().slice(0, 8000);
    recordStatus.textContent = captureError || (recordText.value ? "" : "Nenhuma fala foi transcrita.");
    showRecording(recordText.value ? "review" : "idle");
    updateRecordingButtons();
  };
  recordStatus.textContent = "Abrindo o microfone…";
  recordStop.disabled = false;
  try {
    capture.start();
  } catch {
    recognition = null;
    recordStatus.textContent = "Não foi possível iniciar a transcrição.";
    updateRecordingButtons();
  }
});

recordStop.addEventListener("click", () => {
  if (!recognition) return;
  clearInterval(timer);
  recordStop.disabled = true;
  recordStatus.textContent = "Finalizando a transcrição…";
  recognition.stop();
});

recordText.addEventListener("input", updateRecordingButtons);
recordDiscard.addEventListener("click", () => {
  recordText.value = "";
  recordStatus.textContent = "Transcrição descartada.";
  showRecording("idle");
  updateRecordingButtons();
});

recordSave.addEventListener("click", async () => {
  const transcript = recordText.value.trim();
  if (!recordingReady || saving || !transcript) return;
  saving = true;
  updateRecordingButtons();
  try {
    const saved = await api(recordApi, { method: "POST", body: { transcript, duration_s: durationSeconds, confirmed: true } });
    if (typeof saved?.id !== "string" || !saved.id.trim()) {
      throw new Error("O módulo de gravações não confirmou que o texto foi salvo.");
    }
    recordText.value = "";
    recordStatus.textContent = "Transcrição salva.";
    showRecording("idle");
  } catch (error) {
    recordStatus.textContent = error.message;
  } finally {
    saving = false;
    updateRecordingButtons();
  }
});

document.addEventListener("visibilitychange", () => {
  if (document.hidden) cancelCapture();
});
window.addEventListener("pagehide", cancelCapture);
