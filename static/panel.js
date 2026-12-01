/* Painel do CEO: tarefas, testes, produtos, gravações, evidências e conversas. */
"use strict";

let state = null;
let lastSnapshot = "";
let draftKey = null;     // chave de idempotência do rascunho: reenvio não duplica a tarefa
let draftSource = "text";
let draftOrigin = "";
let employeeOptions;
const seen = new Set();
const openTimelines = new Map();

const COLUMNS = [
  { status: "sent", label: "Enviadas", color: "#f5a524" },
  { status: "accepted", label: "Aceitas", color: "#38bdf8" },
  { status: "rejected", label: "Recusadas", color: "#e5484d" },
  { status: "completed", label: "Concluídas", color: "#00e6be" },
];

/* ---------- navegação ---------- */
$$(".side nav button").forEach((b) => b.addEventListener("click", () => {
  if (b.dataset.view !== "missions") cancelMissionVoice?.();
  if (b.dataset.view !== "tests") cancelTrainingVoice?.();
  $$(".side nav button").forEach((x) => x.classList.toggle("active", x === b));
  $$("[data-section]").forEach((s) => s.classList.toggle("hidden", s.dataset.section !== b.dataset.view));
  if (b.dataset.view === "catalog") loadCatalog();
  if (b.dataset.view === "employees") loadEmployees().catch((err) => toast(err.message, true));
  if (b.dataset.view === "knowledge") loadKnowledge().catch((err) => toast(err.message, true));
  if (b.dataset.view === "evidence") loadReports().catch((err) => toast(err.message, true));
}));

/* ---------- estado ---------- */
async function refresh() {
  const next = await api("/api/state/");
  const snapshot = JSON.stringify({ ...next, server_time: null });
  if (snapshot === lastSnapshot) return;
  lastSnapshot = snapshot;
  state = next;
  render();
}

function fillEmployeeSelects() {
  const opts = state.employees.map((s) => `<option value="${s.id}">${esc(s.name)}</option>`).join("");
  if (opts === employeeOptions) return;
  employeeOptions = opts;
  for (const [id, firstOption] of [
    ["#d-assignee", '<option value="">Selecione…</option>'],
    ["#t-assignee", '<option value="all">Todos os funcionários</option>'],
    ["#training-assignee", '<option value="">Selecione…</option>'],
  ]) {
    const select = $(id);
    const selected = select.value;
    select.innerHTML = firstOption + opts;
    if (Array.from(select.options).some((option) => option.value === selected)) select.value = selected;
  }
}

function render() {
  const m = state.metrics;
  const mode = liveEnabled ? "Gemini · voz e treinamentos" : state.ai_enabled ? "provedor externo + validação" : "regras locais (demo)";
  $("#mode-pill").innerHTML = `IA: <b>${mode}</b>`;
  fillEmployeeSelects();

  const kpi = (label, value, hint, pct) => `<div class="kpi"><div class="label">${label}</div><div class="value">${value}</div>
    <div class="hint">${hint}</div>${pct !== undefined ? `<div class="bar"><i style="width:${pct ?? 0}%"></i></div>` : ""}</div>`;
  $("#kpis").innerHTML =
    kpi("Envio → aceite", duration(m.median_send_to_accept_s), "mediana · meta: −30% vs. referência") +
    kpi("Conclusão", m.completion_rate === null ? "—" : m.completion_rate + "%", `${m.by_status.completed} concluída(s)`, m.completion_rate) +
    kpi("Recusas", m.by_status.rejected, m.rejection_rate === null ? "—" : `${m.rejection_rate}% das tarefas enviadas`) +
    kpi("Testes", m.tests_avg === null ? "—" : m.tests_avg + "%", `nota média · ${m.tests_done} respondido(s)`, m.tests_avg);

  $("#team").innerHTML = state.employees.map((s) => {
    const open = state.missions.filter((x) => x.assignee_id === s.id && ["sent", "accepted"].includes(x.status)).length;
    return `<a href="/relogio/?funcionario=${s.id}" title="Abrir o relógio de ${esc(s.name)}">⌚ ${esc(s.name)} · <b>${open}</b> em aberto</a>`;
  }).join("");

  $("#board").innerHTML = COLUMNS.map((col) => {
    const items = state.missions.filter((x) => x.status === col.status);
    return `<div class="col"><div class="col-head"><span><i class="dot" style="background:${col.color}"></i>${col.label}</span><span class="count">${items.length}</span></div>
      ${items.length ? items.map(missionCard).join("") : '<div class="empty">Nenhuma</div>'}</div>`;
  }).join("");
  state.missions.forEach((x) => seen.add(x.id + x.status));

  renderTests();
  renderRecordings();
  renderGoals();
  renderVoice();
}

function missionCard(x) {
  const fresh = !seen.has(x.id + x.status) && seen.size ? " fresh" : "";
  const late = isLate(x) ? '<span class="chip late">Atrasada</span>' : "";
  const verified = x.verified_at ? '<span class="chip verified">Verificada</span>' : "";
  const voice = x.source === "voice" ? '<span class="chip">por voz</span>' : "";
  const actions = [];
  if (x.status === "completed" && !x.verified_at) actions.push(`<button class="btn btn-action btn-sm" data-act="verify" data-id="${x.id}">Verificar</button>`);
  if (["sent", "accepted"].includes(x.status)) actions.push(`<button class="btn btn-danger-ghost btn-sm" data-act="cancel" data-id="${x.id}">Cancelar</button>`);
  actions.push(`<button class="btn btn-ghost btn-sm" data-act="timeline" data-id="${x.id}">Trilha</button>`);
  return `<article class="mcard${fresh}${x.status === "rejected" ? " rejected" : ""}">
    <h3>${esc(x.title)}</h3>
    <div class="meta"><span>${esc(x.assignee_name)}</span>${x.due_at ? `<span>· até ${dayTime(x.due_at)}</span>` : ""}${late}${verified}${voice}</div>
    ${x.reject_reason ? `<p class="reason"><b>Motivo da recusa:</b> ${esc(x.reject_reason)}</p>` : ""}
    ${x.description ? `<p style="font-size:13px;color:var(--muted-ink)">${esc(x.description)}</p>` : ""}
    <div class="times"><span>Enviada</span><b>${hhmm(x.created_at)}</b>
      ${x.accepted_at ? `<span>Aceita</span><b>${hhmm(x.accepted_at)}</b>` : ""}
      ${x.rejected_at ? `<span>Recusada</span><b>${hhmm(x.rejected_at)}</b>` : ""}
      ${x.completed_at ? `<span>Concluída</span><b>${hhmm(x.completed_at)}</b>` : ""}
      ${x.verified_at ? `<span>Verificada</span><b>${hhmm(x.verified_at)}</b>` : ""}</div>
    <div class="actions">${actions.join("")}</div>
    <div class="timeline${openTimelines.has(x.id) ? "" : " hidden"}" id="tl-${x.id}">${openTimelines.get(x.id) || ""}</div>
  </article>`;
}

$("#board").addEventListener("click", async (e) => {
  const b = e.target.closest("[data-act]");
  if (!b) return;
  const id = b.dataset.id;
  if (b.dataset.act === "timeline") {
    const tl = $(`#tl-${id}`);
    if (openTimelines.has(id)) { openTimelines.delete(id); tl.classList.add("hidden"); return; }
    const data = await api(`/api/missions/${id}/events/`);
    const names = { mission_created: "criada", assigned: "enviada ao relógio", accepted: "aceita", rejected: "recusada", completed: "concluída", verified: "verificada", cancelled: "cancelada" };
    const html = data.events.map((ev) => `<span>${dayTime(ev.occurred_at)} · ${names[ev.type] || ev.type} por ${esc(ev.actor)}${ev.reason ? ` — “${esc(ev.reason)}”` : ""}</span>`).join("");
    openTimelines.set(id, html);
    tl.innerHTML = html;
    tl.classList.remove("hidden");
    return;
  }
  if (b.dataset.act === "cancel" && !confirm("Cancelar esta tarefa? Ela some do relógio do funcionário.")) return;
  b.disabled = true;
  try {
    await api(`/api/missions/${id}/${b.dataset.act}/`, { method: "POST", body: {} });
    toast(b.dataset.act === "verify" ? "Tarefa verificada." : "Tarefa cancelada.");
    await refresh();
  } catch (err) { toast(err.message, true); b.disabled = false; }
});

/* ---------- comando → rascunho → enviar ---------- */
async function sendCommand(text, channel) {
  const reply = $("#assistant-reply");
  reply.classList.remove("hidden");
  reply.innerHTML = '<p class="sub">Estruturando…</p>';
  try {
    const res = await api("/api/voice/", { method: "POST", body: { text, channel } });
    reply.innerHTML = `<p class="sub"><b>Você:</b> ${esc(text)}</p><p style="font-size:14px">${esc(res.reply)}</p>`;
    reply.appendChild(feedbackControls(res.log_id));
    if (res.draft) openDraft(res.draft, channel, text);
    refresh();
  } catch (err) {
    reply.innerHTML = `<div class="warn-box">${esc(err.message)}</div>`;
  }
}

function toLocalInput(iso) {
  if (!iso) return "";
  const d = new Date(iso);
  const pad = (n) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`;
}

function openDraft(draft, channel, origin) {
  draftKey = uuid();
  draftSource = channel;
  draftOrigin = origin;
  $("#d-title").value = draft.title || "";
  $("#d-assignee").value = draft.assignee_id || "";
  $("#d-due").value = toLocalInput(draft.due_at);
  $("#d-desc").value = draft.description || "";
  $("#draft-warnings").innerHTML = (draft.warnings || []).map((w) => `<div class="warn-box">${esc(w)}</div>`).join("");
  $("#draft").classList.remove("hidden");
  $("#d-title").focus();
}
function closeDraft() { $("#draft").classList.add("hidden"); draftKey = null; }

$("#command-form").addEventListener("submit", (e) => {
  e.preventDefault();
  const text = $("#command").value.trim();
  if (text) sendCommand(text, "text");
});
$("#command").addEventListener("keydown", (e) => {
  if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); $("#command-form").requestSubmit(); }
});
$("#draft-discard").addEventListener("click", closeDraft);

$("#draft").addEventListener("submit", async (e) => {
  e.preventDefault();
  const button = $("#draft-send");
  button.disabled = true;
  try {
    const res = await api("/api/missions/", { method: "POST", body: {
      idempotency_key: draftKey, title: $("#d-title").value, assignee_id: Number($("#d-assignee").value) || null,
      due_at: $("#d-due").value || null, description: $("#d-desc").value, source: draftSource, origin_text: draftOrigin } });
    toast(res.duplicate ? "Esta tarefa já tinha sido enviada (sem duplicar)." : `Tarefa enviada ao relógio de ${res.mission.assignee_name}.`);
    closeDraft();
    $("#command").value = "";
    $("#assistant-reply").classList.add("hidden");
    await refresh();
  } catch (err) {
    toast(err.message + " Você pode tentar de novo com segurança.", true);
  } finally {
    button.disabled = false;
  }
});

async function delegateVoice(text, key = uuid()) {
  const reply = $("#assistant-reply");
  closeDraft();
  reply.classList.remove("hidden");
  reply.innerHTML = '<p class="sub">Identificando o funcionário e a tarefa…</p>';
  try {
    const { mission } = await api("/api/missions/delegate/", {
      method: "POST", body: { text, idempotency_key: key },
    });
    reply.textContent = `${mission.title} · enviada ao relógio de ${mission.assignee_name}.`;
    $("#command").value = "";
    refresh().catch(() => {});
  } catch (err) {
    reply.innerHTML = `<div class="warn-box">${esc(err.message)}</div>`;
    const retry = document.createElement("button");
    retry.type = "button";
    retry.className = "btn btn-ghost btn-sm";
    const rejected = err.status === 400;
    retry.textContent = rejected ? "Revisar como rascunho" : "Tentar o envio por voz novamente";
    retry.addEventListener("click", () => rejected ? sendCommand(text, "voice") : delegateVoice(text, key));
    reply.appendChild(retry);
  }
}

const cancelMissionVoice = setupVoiceButton({ button: $("#ptt"), hint: $("#ptt-hint"), idleHint: $("#ptt-hint").innerHTML, fallbackInput: $("#command"),
  onFinal: (text) => {
    $("#command").value = text;
    return liveEnabled ? delegateVoice(text) : sendCommand(text, "voice");
  } });

/* ---------- funcionários ---------- */
async function loadEmployees() {
  const { employees } = await api("/api/employees/");
  $("#employee-rows").innerHTML = employees.length ? employees.map((person) => `<tr>
    <td><b>${esc(person.name)}</b></td>
    <td>${person.code ? `<code>${esc(person.code)}</code>` : `<form class="employee-code-form" data-employee="${person.id}">
      <label class="sr-only" for="code-${person.id}">Código de ${esc(person.name)}</label>
      <input class="input employee-code" id="code-${person.id}" name="code" placeholder="Sem código" pattern="[A-Za-z0-9]{6,16}" maxlength="16" required>
      <button class="btn btn-ghost btn-sm" type="submit">Salvar código</button></form>`}</td>
    <td><a class="btn btn-ghost btn-sm" href="/relogio/?funcionario=${person.id}">Ver relógio</a></td>
  </tr>`).join("") : '<tr><td class="empty" colspan="3">Nenhum funcionário cadastrado.</td></tr>';
}

async function saveEmployee(form, path, body, message) {
  const button = $("button[type=submit]", form);
  button.disabled = true;
  try {
    await api(path, { method: "POST", body });
    form.reset();
    toast(message);
    await Promise.all([loadEmployees(), refresh()]);
  } catch (err) {
    toast(err.message, true);
  } finally {
    button.disabled = false;
  }
}

$("#employee-form").addEventListener("submit", (event) => {
  event.preventDefault();
  saveEmployee(event.currentTarget, "/api/employees/", {
    name: $("#employee-name").value.trim(), code: $("#employee-code").value.trim(),
  }, "Funcionário cadastrado.");
});

$("#employee-rows").addEventListener("submit", (event) => {
  event.preventDefault();
  const form = event.target;
  saveEmployee(form, `/api/employees/${form.dataset.employee}/code/`, { code: form.elements.code.value.trim() }, "Código cadastrado.");
});

$("#employee-copy-link").addEventListener("click", async () => {
  const field = $("#employee-watch-url");
  try {
    await navigator.clipboard.writeText(field.value);
    toast("Link copiado.");
  } catch {
    field.select();
  }
});

/* ---------- testes ---------- */
let trainingAttempt;
let trainingBusy = false;
async function sendGeneratedTraining(text, assignee, source = "text") {
  if (trainingBusy) return;
  const body = { text, assignee_id: assignee, source };
  const signature = JSON.stringify(body);
  if (trainingAttempt?.signature !== signature) trainingAttempt = { signature, key: uuid() };
  body.idempotency_key = trainingAttempt.key;
  const result = $("#training-result");
  const button = $("#training-send");
  const mic = $("#training-mic");
  trainingBusy = true;
  button.disabled = true;
  mic.disabled = true;
  result.hidden = false;
  result.textContent = "Gerando orientações e perguntas…";
  try {
    const { training } = await api("/api/trainings/generate/", { method: "POST", body });
    result.textContent = `${training.title} · enviado ao relógio de ${training.assignee_name}.`;
    $("#training-text").value = "";
    trainingAttempt = null;
    refresh().catch(() => {});
  } catch (err) {
    result.textContent = err.message;
    if (source === "voice") {
      const retry = document.createElement("button");
      retry.type = "button";
      retry.className = "btn btn-ghost btn-sm";
      retry.textContent = "Tentar o envio por voz novamente";
      retry.addEventListener("click", () => sendGeneratedTraining(text, null, "voice"));
      result.append(" ", retry);
    }
  } finally {
    trainingBusy = false;
    button.disabled = false;
    mic.disabled = false;
  }
}

$("#training-form").addEventListener("submit", (e) => {
  e.preventDefault();
  if ($("#training-mic").getAttribute("aria-pressed") === "true") return;
  sendGeneratedTraining($("#training-text").value.trim(), Number($("#training-assignee").value) || null);
});
const cancelTrainingVoice = setupVoiceButton({ button: $("#training-mic"), hint: $("#training-hint"), idleHint: $("#training-hint").innerHTML,
  fallbackInput: $("#training-text"), geminiOnly: true, onFinal: (text) => {
    $("#training-text").value = text;
    return sendGeneratedTraining(text, null, "voice");
  } });

function questionBlock(n) {
  const el = document.createElement("fieldset");
  el.className = "qblock";
  el.innerHTML = `<legend>Pergunta ${n}</legend>
    <input class="input q-prompt" maxlength="240" placeholder="Enunciado" required>
    ${[0, 1, 2, 3].map((k) => `<label class="qopt"><input type="radio" name="q${n}-correct" value="${k}" ${k === 0 ? "checked" : ""} aria-label="Alternativa ${k + 1} é a correta">
      <input class="input q-opt" maxlength="120" placeholder="Alternativa ${k + 1}${k < 2 ? "" : " (opcional)"}" ${k < 2 ? "required" : ""}></label>`).join("")}
    <small class="sub">Marque o círculo da alternativa correta.</small>
    ${n > 1 ? '<button type="button" class="btn btn-ghost btn-sm q-remove">Remover pergunta</button>' : ""}`;
  return el;
}
let qCounter = 0;
function addQuestion() { qCounter += 1; $("#t-questions").appendChild(questionBlock(qCounter)); }
addQuestion();
$("#t-add").addEventListener("click", () => { if ($("#t-questions").children.length < 20) addQuestion(); });
$("#t-questions").addEventListener("click", (e) => { if (e.target.closest(".q-remove")) e.target.closest(".qblock").remove(); });

$("#test-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const questions = [];
  try {
    $$(".qblock").forEach((b, i) => {
      const opts = $$(".q-opt", b).map((x) => x.value.trim());
      const chosen = Number($("input[type=radio]:checked", b).value);
      if (!opts[chosen]) throw new Error(`Na pergunta ${i + 1}, a alternativa marcada como correta está vazia.`);
      const filled = opts.map((o, k) => ({ o, k })).filter((x) => x.o);
      questions.push({ prompt: $(".q-prompt", b).value, options: filled.map((x) => x.o), correct: filled.findIndex((x) => x.k === chosen) });
    });
    const target = $("#t-assignee").value;
    await api("/api/trainings/", { method: "POST", body: { title: $("#t-title").value, assignee_id: target === "all" ? "all" : Number(target), questions } });
    toast("Teste enviado ao relógio.");
    $("#test-form").reset();
    $("#t-questions").innerHTML = "";
    qCounter = 0;
    addQuestion();
    await refresh();
  } catch (err) { toast(err.message, true); }
});

function renderTests() {
  $("#test-rows").innerHTML = state.trainings.length ? state.trainings.map((t) => `<tr>
    <td><b>${esc(t.title)}</b><br><span style="color:var(--muted-ink)">${t.questions.length} pergunta(s)</span>
      ${t.instructions ? `<details><summary>Orientações</summary><p class="training-instructions">${esc(t.instructions)}</p></details>` : ""}</td>
    <td>${esc(t.assignee_name)}</td>
    <td>${t.completed_at ? `<span class="${t.score >= 70 ? "ok" : "bad"}">${t.score}%</span> · ${dayTime(t.completed_at)}` : '<span class="chip sent">Aguardando</span>'}</td>
    <td><button class="btn btn-danger-ghost btn-sm" data-del-test="${t.id}">Excluir</button></td></tr>`).join("")
    : '<tr><td colspan="4" class="empty">Nenhum teste ainda.</td></tr>';
}
$("#test-rows").addEventListener("click", async (e) => {
  const b = e.target.closest("[data-del-test]");
  if (!b || !confirm("Excluir este teste?")) return;
  try { await api(`/api/trainings/${b.dataset.delTest}/delete/`, { method: "POST", body: {} }); await refresh(); }
  catch (err) { toast(err.message, true); }
});

/* ---------- base de conhecimento e relatórios ---------- */
async function loadKnowledge() {
  const { documents } = await api("/api/knowledge/");
  $("#knowledge-rows").innerHTML = documents.length ? documents.map((doc) => `<tr>
    <td><b>${esc(doc.name)}</b><br><small>${dayTime(doc.created_at)}</small></td>
    <td>${doc.has_text ? "Disponível para treinamentos" : "PDF sem texto pesquisável"}</td>
    <td><a class="btn btn-ghost btn-sm" href="/api/knowledge/${encodeURIComponent(doc.id)}/pdf/">Baixar PDF</a></td>
  </tr>`).join("") : '<tr><td colspan="3" class="empty">Nenhum PDF cadastrado.</td></tr>';
}

$("#knowledge-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const form = e.currentTarget;
  const button = $("button[type=submit]", form);
  button.disabled = true;
  try {
    await api("/api/knowledge/", { method: "POST", body: new FormData(form) });
    form.reset();
    toast("PDF cadastrado.");
    await loadKnowledge();
  } catch (err) {
    toast(err.message, true);
  } finally {
    button.disabled = false;
  }
});

async function loadReports() {
  const { reports } = await api("/api/reports/");
  const date = (value) => new Date(value).toLocaleDateString("pt-BR", { timeZone: "America/Sao_Paulo" });
  const counts = (m) => `<span>Enviadas <b>${m.by_status.sent}</b></span><span>Aceitas <b>${m.by_status.accepted}</b></span>
    <span>Concluídas <b>${m.by_status.completed}</b></span><span>Recusadas <b>${m.by_status.rejected}</b></span>
    <span>Testes respondidos <b>${m.tests_done}</b></span><span>Nota média <b>${m.tests_avg === null ? "—" : m.tests_avg + "%"}</b></span>`;
  $("#report-list").innerHTML = reports.length ? reports.map((r, i) => `<details class="card" ${i === 0 ? "open" : ""}>
    <summary>${date(r.period_start)} a ${date(r.period_end)} · gerado às ${hhmm(r.period_end)}</summary>
    <div class="report-metrics">${counts(r.metrics)}</div>
    <div class="report-employees"><table class="data"><thead><tr><th>Funcionário</th><th>Indicadores</th></tr></thead>
      <tbody>${Object.values(r.employees).map((e) => `<tr><td>${esc(e.nome)}</td><td><div class="report-metrics">${counts(e.metricas)}</div></td></tr>`).join("")}</tbody>
    </table></div></details>`).join("") : '<div class="card empty">Nenhum relatório gerado.</div>';
}

$("#report-generate").addEventListener("click", async (e) => {
  const button = e.currentTarget;
  button.disabled = true;
  try {
    await api("/api/reports/", { method: "POST" });
    await loadReports();
    toast("Relatório gerado.");
  } catch (err) {
    toast(err.message, true);
  } finally {
    button.disabled = false;
  }
});

/* ---------- produtos ---------- */
let catalogItems = [];
async function loadCatalog() { catalogItems = (await api("/api/catalog/")).items; renderCatalog(); }
function renderCatalog() {
  const q = $("#catalog-filter").value.toLowerCase();
  $("#catalog-rows").innerHTML = catalogItems
    .filter((i) => !q || (i.name + " " + i.sku).toLowerCase().includes(q))
    .map((i) => `<tr><td><b>${esc(i.sku)}</b></td><td>${esc(i.name)}<br><span style="color:var(--muted-ink)">${esc(i.description)}</span>
      ${i.application ? `<br><span style="color:var(--muted-ink)">Aplicação: ${esc(i.application)}</span>` : ""}</td>
      <td>${i.price ? esc(i.price) + (i.unit ? " / " + esc(i.unit) : "") : '<span style="color:var(--muted-ink)">não consta</span>'}</td>
      <td>${esc(i.source)} · ${esc(i.version)}<br><span style="color:var(--muted-ink)">${new Date(i.reviewed_at + "T12:00").toLocaleDateString("pt-BR")}</span></td>
      <td><button class="btn btn-danger-ghost btn-sm" data-del-sku="${esc(i.sku)}">Remover</button></td></tr>`).join("")
    || '<tr><td colspan="5" class="empty">Nenhum produto.</td></tr>';
}
$("#catalog-filter").addEventListener("input", renderCatalog);
$("#product-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  try {
    await api("/api/catalog/", { method: "POST", body: { sku: $("#p-sku").value, name: $("#p-name").value, description: $("#p-desc").value,
      application: $("#p-app").value, unit: $("#p-unit").value, price: $("#p-price").value } });
    toast("Produto lançado. O agente do relógio já pode consultar.");
    $("#product-form").reset();
    loadCatalog();
  } catch (err) { toast(err.message, true); }
});
$("#catalog-rows").addEventListener("click", async (e) => {
  const b = e.target.closest("[data-del-sku]");
  if (!b || !confirm(`Remover o produto ${b.dataset.delSku}?`)) return;
  try { await api(`/api/catalog/${encodeURIComponent(b.dataset.delSku)}/delete/`, { method: "POST", body: {} }); loadCatalog(); }
  catch (err) { toast(err.message, true); }
});

/* ---------- gravações ---------- */
function renderRecordings() {
  $("#rec-list").innerHTML = state.recordings.length ? state.recordings.map((r) => `<article class="card rec-card">
    <div class="rec-head"><b>${esc(r.user)}</b><span class="sub">${dayTime(r.created_at)} · ${duration(r.duration_s)}</span>
      <button class="btn btn-danger-ghost btn-sm" data-del-rec="${r.id}">Excluir</button></div>
    ${r.has_audio ? `<audio controls preload="none" src="/api/recordings/${r.id}/audio/"></audio>` : ""}
    <p class="${r.transcript ? "" : "sub"}">${r.transcript ? esc(r.transcript) : "Sem transcrição."}</p></article>`).join("")
    : '<div class="empty">Nenhuma gravação ainda. O funcionário grava pelo botão Gravar do relógio.</div>';
}
$("#rec-list").addEventListener("click", async (e) => {
  const b = e.target.closest("[data-del-rec]");
  if (!b || !confirm("Excluir esta gravação? Não dá para desfazer.")) return;
  try { await api(`/api/recordings/${b.dataset.delRec}/delete/`, { method: "POST", body: {} }); await refresh(); }
  catch (err) { toast(err.message, true); }
});

/* ---------- evidências e conversas ---------- */
function renderGoals() {
  const m = state.metrics;
  const goal = (label, value, target, ok) => `<div class="goal"><span class="label">${label}</span>
    <span class="value ${ok === null ? "" : ok ? "ok" : "bad"}">${value}</span><span class="target">${target}</span></div>`;
  const pct = (v) => (v === null ? "—" : v + "%");
  $("#goals").innerHTML =
    goal("Tempo envio → aceite", duration(m.median_send_to_accept_s), "Mediana. Meta: reduzir 30% vs. referência medida na loja.", null) +
    goal("Aceite → conclusão", duration(m.median_accept_to_complete_s), "Mediana do tempo de execução.", null) +
    goal("Conclusão", pct(m.completion_rate), "Meta ≥ 80%, sem queda de qualidade.", m.completion_rate === null ? null : m.completion_rate >= 80) +
    goal("Recusas", `${m.by_status.rejected}`, "Cada recusa tem motivo registrado: sinal do que atrapalha a execução.", null) +
    goal("Voz / agente", pct(m.voice_accuracy), `${m.voice_rated} de ${m.voice_commands} avaliados. Meta ≥ 90%.`, m.voice_accuracy === null ? null : m.voice_accuracy >= 90) +
    goal("Testes", pct(m.tests_avg), `Nota média de ${m.tests_done} teste(s) respondido(s).`, null) +
    goal("Segurança", m.denied_access, "Acessos indevidos bloqueados e registrados. Meta: zero incidentes críticos.", null) +
    goal("Custo (IA externa)", m.ai_calls, "Medir; teto a aprovar. Modo demo não gera custo.", null);
}

function renderVoice() {
  const intents = { create_draft: "Rascunho de tarefa", team_status: "Resumo da equipe", get_my_missions: "Minhas tarefas", get_my_tests: "Meus testes",
    accept: "Aceitar tarefa", complete: "Concluir tarefa", lookup_catalog: "Consulta de produto", escalate: "Escalado (técnico)" };
  $("#voice-rows").innerHTML = state.voice_log.length ? state.voice_log.map((v) => `<tr>
    <td>${dayTime(v.created_at)}</td><td>${esc(v.user)}</td><td>${esc(v.transcript)}</td>
    <td><b>${intents[v.intent] || esc(v.intent)}</b>${v.mode === "ai" ? " · IA" : ""}<br><span style="color:var(--muted-ink)">${esc(v.reply)}</span></td>
    <td>${v.correct === null ? "—" : v.correct ? '<span class="ok">Sim</span>' : '<span class="bad">Não</span>'}</td></tr>`).join("")
    : '<tr><td colspan="5" class="empty">Nenhuma conversa ainda.</td></tr>';
}

poll(refresh, 3000);
