/* Relógio Prontifa: Tarefas · Conversar (agente) · Teste · Gravar.
   Funcionário usa; CEO abre em modo espelho (somente leitura). O estado no servidor é a fonte de verdade. */
"use strict";

const MIRROR = window.PRONTIFA.mirror;
let data = { missions: [], trainings: [] };
let lastSnapshot = "";
let knownTasks = null;
let currentTask = null;
let screen = "home";

/* ---------- navegação entre telas ---------- */
function go(name) {
  if (screen === "record" && name !== "record") stopRecording();
  if (screen === "chat" && name !== "chat") cancelChatVoice?.();
  if (screen === "reject" && name !== "reject") cancelReasonVoice?.();
  screen = name;
  $$(".screen").forEach((s) => s.classList.toggle("active", s.dataset.screen === name));
  $("#face").scrollTop = 0;
  if (name === "tasks") renderTasks();
  if (name === "tests") renderTests();
  if (name === "task") renderTask();
  if (name === "reject") { $("#reason").value = ""; syncRejectBtn(); }
}
document.addEventListener("click", (e) => {
  const b = e.target.closest("[data-go]");
  if (b) go(b.dataset.go);
});

function mirrorBlock() {
  toast("Visualização do CEO: só o funcionário responde no relógio dele.", true);
  return true;
}

/* ---------- relógio ---------- */
function tick() {
  const now = new Date();
  const t = now.toLocaleTimeString("pt-BR", { hour: "2-digit", minute: "2-digit" });
  $("#clock").textContent = t;
  $$(".mini-clock").forEach((el) => (el.textContent = t));
  $("#date").textContent = now.toLocaleDateString("pt-BR", { weekday: "short", day: "2-digit", month: "short" });
}
tick();
setInterval(tick, 10000);

/* ---------- estado ---------- */
function stateUrl() {
  return MIRROR ? `/api/state/?as=${encodeURIComponent($("#mirror-select").value)}` : "/api/state/";
}

async function refresh() {
  if (MIRROR && !$("#mirror-select").value) return;
  try {
    const next = await api(stateUrl());
    setConn(true);
    const sent = next.missions.filter((m) => m.status === "sent");
    if (knownTasks) {
      const fresh = sent.filter((m) => !knownTasks.has(m.id));
      if (fresh.length) notifyNew(fresh[0]);
    }
    knownTasks = new Set([...(knownTasks || []), ...sent.map((m) => m.id)]);
    const snapshot = JSON.stringify({ m: next.missions, t: next.trainings });
    if (snapshot === lastSnapshot) return;
    lastSnapshot = snapshot;
    data = next;
    renderHome();
    if (screen === "tasks") renderTasks();
    if (screen === "task") renderTask();
    if (screen === "tests") renderTests();
  } catch (e) {
    setConn(false);
    throw e;
  }
}

function setConn(ok) {
  $("#conn").classList.toggle("off", !ok);
  $("#conn span").textContent = ok ? "Conectado" : "Sem conexão";
}

function notifyNew(m) {
  if (navigator.vibrate) navigator.vibrate([200, 100, 200]);
  const c = $("#case");
  c.classList.remove("buzz");
  void c.offsetWidth;
  c.classList.add("buzz");
  if (!MIRROR) Speech.say(`Nova tarefa: ${m.title}.`);
}

const pendingTasks = () => data.missions.filter((m) => m.status === "sent");
const openTasks = () => data.missions.filter((m) => ["sent", "accepted"].includes(m.status));
const pendingTests = () => data.trainings.filter((t) => !t.completed_at);

function renderHome() {
  const p = pendingTasks().length;
  const t = pendingTests().length;
  const bt = $("#badge-tasks");
  bt.textContent = p;
  bt.classList.toggle("hidden", !p);
  const bq = $("#badge-tests");
  bq.textContent = t;
  bq.classList.toggle("hidden", !t);
  const pill = $("#alert-pill");
  pill.classList.toggle("hidden", !p);
  pill.textContent = p === 1 ? "1 tarefa nova · toque para ver" : `${p} tarefas novas · toque para ver`;
}

/* ---------- tarefas ---------- */
function statusChip(m) {
  const late = isLate(m) ? '<span class="chip late">Atrasada</span>' : "";
  return `<span class="chip ${m.status}">${esc(m.status_label)}</span>${late}`;
}

function renderTasks() {
  const order = { sent: 0, accepted: 1, rejected: 2, completed: 3 };
  const items = data.missions.slice().sort((a, b) => order[a.status] - order[b.status] || new Date(b.created_at) - new Date(a.created_at));
  $("#task-list").innerHTML = items.length ? items.map((m) => `
    <button class="item ${m.status === "sent" ? "new" : ""}" data-task="${m.id}">
      <b>${esc(m.title)}</b>
      <span class="meta">${statusChip(m)}${m.due_at ? `<span>até ${dayTime(m.due_at)}</span>` : ""}</span>
    </button>`).join("") : '<p class="empty-w">Nenhuma tarefa. Quando o CEO enviar, ela aparece aqui.</p>';
}
$("#task-list").addEventListener("click", (e) => {
  const b = e.target.closest("[data-task]");
  if (!b) return;
  currentTask = b.dataset.task;
  go("task");
});

function renderTask() {
  const m = data.missions.find((x) => x.id === currentTask);
  const box = $("#task-detail");
  if (!m) { box.innerHTML = '<p class="empty-w">Tarefa não disponível.</p>'; return; }
  let actions = "";
  if (m.status === "sent") {
    actions = `<button class="w-btn" data-act="accept">Aceitar</button><button class="w-btn ghost danger-text" data-go="reject">Recusar</button>`;
  } else if (m.status === "accepted") {
    actions = `<button class="w-btn" data-act="complete">Concluir</button>`;
  } else if (m.status === "rejected") {
    actions = `<p class="note">Você recusou: “${esc(m.reject_reason)}”. O CEO já foi avisado.</p>`;
  } else if (m.status === "completed") {
    actions = `<p class="note">Concluída ${dayTime(m.completed_at)}${m.verified_at ? " · verificada pelo CEO" : ""}.</p>`;
  }
  box.innerHTML = `
    <span class="kicker">De ${esc(m.creator_name)}</span>
    <h3>${esc(m.title)}</h3>
    <div class="meta">${statusChip(m)}${m.due_at ? `<span>até ${dayTime(m.due_at)}</span>` : ""}</div>
    ${m.description ? `<p class="desc">${esc(m.description)}</p>` : ""}
    <div class="actions">${actions}</div>`;
}

async function taskAction(action, extra = {}) {
  if (MIRROR) return mirrorBlock();
  try {
    const res = await api(`/api/missions/${currentTask}/${action}/`, { method: "POST", body: extra });
    data.missions = data.missions.map((m) => (m.id === res.mission.id ? res.mission : m));
    lastSnapshot = "";
    const msg = { accept: "Tarefa aceita.", complete: "Tarefa concluída.", reject: "Recusa enviada ao CEO." }[action];
    toast(msg);
    Speech.say(msg);
    if (navigator.vibrate) navigator.vibrate(60);
    renderHome();
    go(action === "reject" ? "tasks" : "task");
  } catch (err) {
    toast(err.message, true);
  }
}
$("#task-detail").addEventListener("click", (e) => {
  const b = e.target.closest("[data-act]");
  if (b) taskAction(b.dataset.act);
});

/* Recusar exige motivo */
function syncRejectBtn() { $("#reject-send").disabled = $("#reason").value.trim().length < 3; }
$("#reason").addEventListener("input", syncRejectBtn);
$("#reason-chips").addEventListener("click", (e) => {
  const b = e.target.closest("button");
  if (!b) return;
  $("#reason").value = b.textContent;
  syncRejectBtn();
});
$("#reject-send").addEventListener("click", () => taskAction("reject", { reason: $("#reason").value.trim() }));
const reasonHint = document.createElement("p");
reasonHint.className = "hint";
$('[data-screen="reject"]').appendChild(reasonHint);
const cancelReasonVoice = MIRROR ? null : setupVoiceButton({ button: $("#reason-mic"), hint: reasonHint, idleHint: "", fallbackInput: $("#reason"),
  onFinal: (text) => { $("#reason").value = ($("#reason").value + " " + text).trim(); syncRejectBtn(); } });

/* ---------- conversar com o agente ---------- */
function addMsg(text, who) {
  const el = document.createElement("div");
  el.className = `msg ${who}`;
  el.textContent = text;
  $("#chat").appendChild(el);
  el.scrollIntoView({ block: "end" });
  return el;
}

async function ask(text, channel) {
  if (MIRROR) return mirrorBlock();
  addMsg(text, "me");
  const wait = addMsg("…", "bot");
  try {
    const res = await api("/api/voice/", { method: "POST", body: { text, channel } });
    wait.textContent = res.reply;
    if (res.suggested_action && res.mission_id) {
      const b = document.createElement("button");
      b.className = "w-btn";
      b.textContent = res.suggested_action === "accept" ? "Abrir tarefa" : "Abrir tarefa";
      b.addEventListener("click", () => { currentTask = res.mission_id; go("task"); });
      wait.appendChild(b);
    }
    wait.appendChild(feedbackControls(res.log_id));
    Speech.say(res.reply);
  } catch (err) {
    wait.textContent = err.message;
  }
  wait.scrollIntoView({ block: "end" });
}

$("#chat-form").addEventListener("submit", (e) => {
  e.preventDefault();
  const text = $("#chat-input").value.trim();
  if (!text) return;
  $("#chat-input").value = "";
  ask(text, "text");
});
const cancelChatVoice = MIRROR ? null : setupVoiceButton({ button: $("#chat-mic"), hint: $("#chat-hint"),
  idleHint: liveEnabled ? "Toque no microfone para falar e toque novamente para enviar" : "Segure o microfone para falar", fallbackInput: $("#chat-input"),
  onFinal: (text) => ask(text, "voice") });

/* ---------- teste (questionário) ---------- */
let quiz = null;

function renderTests() {
  const items = data.trainings.slice().sort((a, b) => (a.completed_at ? 1 : 0) - (b.completed_at ? 1 : 0));
  $("#test-list").innerHTML = items.length ? items.map((t) => `
    <button class="item ${t.completed_at ? "" : "new"}" data-test="${t.id}" ${t.completed_at ? "disabled" : ""}>
      <b>${esc(t.title)}</b>
      <span class="meta">${t.completed_at ? `<span class="chip completed">Nota ${t.score}%</span>` : `<span class="chip sent">${t.questions.length} pergunta(s)</span>`}</span>
    </button>`).join("") : '<p class="empty-w">Nenhum teste agora. O CEO envia testes sobre a sua função.</p>';
}
$("#test-list").addEventListener("click", (e) => {
  const b = e.target.closest("[data-test]");
  if (!b) return;
  if (MIRROR) return mirrorBlock();
  const t = data.trainings.find((x) => x.id === b.dataset.test);
  quiz = { t, i: 0, answers: [] };
  go("quiz");
  renderQuiz();
});

function renderQuiz() {
  const { t, i } = quiz;
  const q = t.questions[i];
  $("#quiz-step").textContent = `${i + 1}/${t.questions.length}`;
  $("#quiz-body").innerHTML = `<p class="q-title">${esc(t.title)}</p>
    ${t.instructions ? `<details ${i === 0 ? "open" : ""}><summary>Orientações</summary><p class="training-instructions">${esc(t.instructions)}</p></details>` : ""}
    <h3>${esc(q.prompt)}</h3>
    <div class="options">${q.options.map((o, k) => `<button class="opt" data-opt="${k}">${esc(o)}</button>`).join("")}</div>`;
}

$("#quiz-body").addEventListener("click", async (e) => {
  const b = e.target.closest("[data-opt]");
  if (b && quiz) {
    quiz.answers.push(Number(b.dataset.opt));
    quiz.i += 1;
    if (quiz.i < quiz.t.questions.length) return renderQuiz();
    $("#quiz-body").innerHTML = '<p class="hint">Calculando…</p>';
    try {
      const res = await api(`/api/trainings/${quiz.t.id}/answer/`, { method: "POST", body: { answers: quiz.answers } });
      $("#quiz-step").textContent = "Resultado";
      $("#quiz-body").innerHTML = `<div class="score ${res.score >= 70 ? "good" : "low"}">${res.score}%</div>
        <p class="hint">${res.right} de ${res.total} corretas</p>
        <div class="review">${res.review.map((r) => `<div class="${r.chosen === r.correct ? "ok" : "bad"}">
          <b>${esc(r.prompt)}</b><span>${r.chosen === r.correct
            ? `✓ ${esc(r.options[r.correct])}`
            : `✗ Você: ${esc(r.options[r.chosen])} · Certa: ${esc(r.options[r.correct])}`}</span></div>`).join("")}</div>
        <button class="w-btn" data-go="home">Voltar ao início</button>`;
      Speech.say(`Você acertou ${res.right} de ${res.total}.`);
      quiz = null;
      lastSnapshot = "";
      refresh().catch(() => {});
    } catch (err) {
      toast(err.message, true);
      go("tests");
    }
  }
});

/* ---------- gravar áudio ---------- */
let recorder = null;
let chunks = [];
let recStart = 0;
let recTimer = null;
let recBlob = null;
let recRecognition = null;
let recSession = null;
let recText = "";
let recSeconds = 0;
let recAudioURL = null;
let pendingRecording = null;
let recordingStartId = 0;

function recShow(which) {
  ["idle", "live", "review"].forEach((k) => $(`#rec-${k}`).classList.toggle("hidden", k !== which));
}

$("#rec-start").addEventListener("click", async () => {
  if (MIRROR) return mirrorBlock();
  if (!navigator.mediaDevices || !window.MediaRecorder) return toast("Gravação indisponível neste navegador.", true);
  const startButton = $("#rec-start");
  const attempt = ++recordingStartId;
  startButton.disabled = true;
  let stream;
  try {
    stream = await navigator.mediaDevices.getUserMedia({ audio: true });
    if (attempt !== recordingStartId) {
      stream.getTracks().forEach((track) => track.stop());
      return;
    }
    pendingRecording = stream;
    Speech.stop();
    chunks = [];
    recText = "";
    recSession = null;
    const liveText = $("#rec-live-text");
    liveText.textContent = "";
    if (liveEnabled) {
      $("#rec-setup").textContent = "Conectando à transcrição ao vivo…";
      try {
        recSession = await openLiveTranscription(stream, (final, partial, error) => {
          recText = [final, partial].filter(Boolean).join(" ");
          liveText.textContent = error || recText.slice(-300);
        });
      } catch (err) {
        liveText.textContent = `${err.message} O áudio será gravado.`;
      }
    }
    if (attempt !== recordingStartId) {
      recSession?.close();
      stream.getTracks().forEach((track) => track.stop());
      return;
    }
    pendingRecording = null;
    recorder = new MediaRecorder(stream);
    recorder.ondataavailable = (ev) => { if (ev.data.size) chunks.push(ev.data); };
    recorder.onstop = async () => {
      stream.getTracks().forEach((track) => track.stop());
      const transcription = recSession;
      recSession = null;
      if (transcription) {
        liveText.textContent = "Finalizando transcrição…";
        try {
          const { final, partial } = await transcription.stop();
          recText = [final, partial].filter(Boolean).join(" ");
        } catch (err) {
          toast(err.message, true);
        } finally {
          transcription.close();
        }
      }
      recBlob = new Blob(chunks, { type: recorder.mimeType || "audio/webm" });
      recAudioURL = URL.createObjectURL(recBlob);
      $("#rec-audio").src = recAudioURL;
      $("#rec-text").value = recText.trim().slice(0, 8000);
      $("#rec-stop").disabled = false;
      recShow("review");
    };
    recorder.start(1000);
    recStart = Date.now();
    $("#rec-timer").textContent = "00:00";
    recTimer = setInterval(() => {
      const s = Math.floor((Date.now() - recStart) / 1000);
      $("#rec-timer").textContent = `${String(Math.floor(s / 60)).padStart(2, "0")}:${String(s % 60).padStart(2, "0")}`;
      if (s >= 480) stopRecording();
    }, 500);
    if (!liveEnabled) startBrowserTranscript(liveText);
    if (navigator.vibrate) navigator.vibrate(40);
    recShow("live");
  } catch (err) {
    recSession?.close();
    stream?.getTracks().forEach((track) => track.stop());
    toast(err.name === "NotAllowedError" ? "Permita o microfone para gravar." : "Não foi possível iniciar a gravação.", true);
  } finally {
    pendingRecording = null;
    $("#rec-setup").textContent = "Toque para gravar.";
    startButton.disabled = false;
  }
});

function startBrowserTranscript(liveText) {
  const Recognition = window.SpeechRecognition || window.webkitSpeechRecognition;
  if (!Recognition) return;
  const recognition = new Recognition();
  recRecognition = recognition;
  recognition.lang = "pt-BR";
  recognition.continuous = true;
  recognition.interimResults = true;
  recognition.onresult = (event) => {
    recText = Array.from(event.results, (result) => result[0].transcript.trim()).join(" ");
    liveText.textContent = recText.slice(-300);
  };
  try { recognition.start(); } catch { recRecognition = null; }
}

function stopRecording() {
  recordingStartId += 1;
  pendingRecording?.getTracks().forEach((track) => track.stop());
  if (recorder?.state !== "recording") return;
  clearInterval(recTimer);
  recSeconds = Math.round((Date.now() - recStart) / 1000);
  if (recRecognition) {
    try { recRecognition.stop(); } catch { /* o reconhecimento já parou */ }
    recRecognition = null;
  }
  $("#rec-stop").disabled = true;
  recorder.stop();
}
$("#rec-stop").addEventListener("click", stopRecording);
window.addEventListener("pagehide", stopRecording);

function clearRecording() {
  URL.revokeObjectURL(recAudioURL);
  recAudioURL = null;
  recBlob = null;
  $("#rec-audio").removeAttribute("src");
  recShow("idle");
}

$("#rec-discard").addEventListener("click", () => {
  clearRecording();
  toast("Gravação descartada.");
});

$("#rec-send").addEventListener("click", async () => {
  const button = $("#rec-send");
  button.disabled = true;
  const fd = new FormData();
  if (recBlob && recBlob.size) fd.append("audio", recBlob, "gravacao.webm");
  fd.append("transcript", $("#rec-text").value);
  fd.append("duration_s", String(recSeconds));
  fd.append("confirmed", "true");
  try {
    await api("/api/recordings/", { method: "POST", body: fd });
    clearRecording();
    toast("Gravação enviada ao CEO.");
    go("home");
  } catch (err) {
    toast(err.message, true);
  } finally {
    button.disabled = false;
  }
});

/* ---------- modo espelho (CEO) ---------- */
if (MIRROR) {
  $("#mirror-select").addEventListener("change", () => {
    const url = new URL(location.href);
    url.searchParams.set("funcionario", $("#mirror-select").value);
    history.replaceState(null, "", url);
    knownTasks = null;
    lastSnapshot = "";
    go("home");
    refresh().catch(() => {});
  });
}

poll(refresh, 2500);
