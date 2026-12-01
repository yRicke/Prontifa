"use strict";

const liveScript = document.currentScript;
const liveEnabled = liveScript.dataset.enabled === "true";
const pcmWorklet = new URL("pcm-worklet.js", liveScript.src).href;
const geminiSocket = "wss://generativelanguage.googleapis.com/ws/google.ai.generativelanguage.v1beta.GenerativeService.BidiGenerateContentConstrained";

async function openLiveTranscription(stream, onText, { manualTurn = false } = {}) {
  if (!window.AudioContext || !window.AudioWorkletNode || !window.WebSocket) {
    throw new Error("A transcrição ao vivo não está disponível neste navegador.");
  }
  const context = new AudioContext({ sampleRate: 16000 });
  let socket;
  let capture;
  let source;
  let off = false;
  let interrupted = false;
  let final = "";
  let partial = "";
  let flush;
  let finishTurn;

  const close = () => {
    off = true;
    finishTurn?.(false);
    source?.disconnect();
    capture?.disconnect();
    if (capture) capture.port.onmessage = null;
    if (socket && socket.readyState < WebSocket.CLOSING) socket.close();
    if (context.state !== "closed") context.close().catch(() => {});
  };
  const send = (input) => socket.send(JSON.stringify({ realtimeInput: input }));

  try {
    const [session] = await Promise.all([
      api("/api/transcription/session/", { method: "POST", body: { manual_turn: manualTurn } }),
      context.audioWorklet.addModule(pcmWorklet),
      context.resume(),
    ]);
    socket = new WebSocket(`${geminiSocket}?access_token=${encodeURIComponent(session.token)}`);
    socket.binaryType = "arraybuffer";
    await new Promise((resolve, reject) => {
      const fail = (message) => {
        clearTimeout(timeout);
        if (!off) {
          interrupted = true;
          finishTurn?.(false);
          reject(new Error(message));
          onText(final, partial, message);
        }
      };
      const timeout = setTimeout(() => fail("O Gemini demorou para abrir o microfone."), 10000);
      socket.onopen = () => socket.send(JSON.stringify({ setup: session.setup }));
      socket.onerror = () => fail("A conexão com a transcrição ao vivo falhou.");
      socket.onclose = () => fail("A conexão com a transcrição ao vivo foi encerrada.");
      socket.onmessage = (event) => {
        let message;
        try {
          message = JSON.parse(typeof event.data === "string" ? event.data : new TextDecoder().decode(event.data));
        } catch {
          fail("O Gemini retornou um evento de transcrição inválido.");
          return;
        }
        if (message.setupComplete) {
          clearTimeout(timeout);
          resolve();
          return;
        }
        const content = message.serverContent;
        if (!content) return;
        if (content.inputTranscription?.text) {
          final = [final, content.inputTranscription.text.trim()].filter(Boolean).join(" ");
          partial = "";
          finishTurn?.(true);
        }
        if (content.interimInputTranscription) partial = content.interimInputTranscription.text?.trim() || "";
        onText(final, partial);
      };
    });

    source = context.createMediaStreamSource(stream);
    capture = new AudioWorkletNode(context, "microphone-pcm", { channelCount: 1, channelCountMode: "explicit" });
    capture.port.onmessage = ({ data }) => {
      if (data === null) { flush?.(); return; }
      if (socket.readyState !== WebSocket.OPEN) return;
      if (socket.bufferedAmount > 512 * 1024) {
        interrupted = true;
        socket.close();
        return;
      }
      send({ audio: { data: btoa(String.fromCharCode(...data)), mimeType: `audio/pcm;rate=${context.sampleRate}` } });
    };
    if (manualTurn) send({ activityStart: {} });
    source.connect(capture);
    capture.connect(context.destination);
  } catch (err) {
    close();
    throw err;
  }

  return {
    close,
    async stop() {
      if (socket.readyState === WebSocket.OPEN) {
        await new Promise((resolve) => {
          const timeout = setTimeout(resolve, 250);
          flush = () => { clearTimeout(timeout); resolve(); };
          capture.port.postMessage("flush");
        });
        if (socket.readyState === WebSocket.OPEN) {
          if (manualTurn) {
            const finalized = await new Promise((resolve) => {
              const timeout = setTimeout(() => resolve(false), 5500);
              finishTurn = (value) => { clearTimeout(timeout); resolve(value); };
              send({ activityEnd: {} });
            });
            interrupted ||= !finalized;
          } else {
            send({ audioStreamEnd: true });
            await new Promise((resolve) => setTimeout(resolve, 1600));
          }
        }
      }
      close();
      return { final, partial, interrupted };
    },
  };
}

function setupVoiceButton({ button, hint, idleHint, onFinal, fallbackInput, geminiOnly = false }) {
  if (!liveEnabled && !geminiOnly) {
    return setupPTT({ button, hint, idleHint, onFinal, fallbackInput });
  }
  let microphone;
  let session;
  let limit;
  let captureId = 0;
  hint.innerHTML = idleHint;
  button.setAttribute("aria-pressed", "false");

  function reset() {
    captureId += 1;
    clearTimeout(limit);
    microphone?.getTracks().forEach((track) => track.stop());
    microphone = null;
    session?.close();
    session = null;
    button.classList.remove("listening");
    button.setAttribute("aria-pressed", "false");
    button.disabled = false;
    hint.innerHTML = idleHint;
  }

  async function finish() {
    if (!session || button.disabled) return;
    const id = captureId;
    button.disabled = true;
    clearTimeout(limit);
    hint.textContent = "Finalizando transcrição…";
    try {
      microphone?.getTracks().forEach((track) => track.stop());
      const { final, partial, interrupted } = await session.stop();
      if (id !== captureId) return;
      if (interrupted || partial || !final) {
        if (fallbackInput && (final || partial)) fallbackInput.value = [final, partial].filter(Boolean).join(" ");
        toast(final || partial ? "Transcrição incompleta. Revise o texto e tente novamente." : "Nenhuma fala foi transcrita.", true);
      } else {
        await onFinal(final);
      }
    } catch (err) {
      toast(err.message, true);
    } finally {
      if (id === captureId) reset();
    }
  }

  button.addEventListener("click", async () => {
    if (session) { await finish(); return; }
    if (!liveEnabled) { toast("Configure GEMINI_API_KEY para usar a voz do Gemini.", true); return; }
    if (!navigator.mediaDevices?.getUserMedia) { toast("Microfone disponível em HTTPS ou localhost.", true); return; }
    button.disabled = true;
    const id = ++captureId;
    hint.textContent = "Conectando ao microfone…";
    try {
      Speech.stop();
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      if (id !== captureId) { stream.getTracks().forEach((track) => track.stop()); return; }
      microphone = stream;
      const opened = await openLiveTranscription(stream, (final, partial, error) => {
        if (id !== captureId) return;
        hint.textContent = error || [final, partial].filter(Boolean).join(" ") || "Ouvindo…";
      }, { manualTurn: true });
      if (id !== captureId) { opened.close(); return; }
      session = opened;
      button.disabled = false;
      button.classList.add("listening");
      button.setAttribute("aria-pressed", "true");
      hint.textContent = "Ouvindo… Toque novamente para concluir.";
      limit = setTimeout(() => {
        reset();
        toast("O tempo de ditado acabou. Inicie uma nova gravação.", true);
      }, 90000);
    } catch (err) {
      if (id !== captureId) return;
      toast(err.name === "NotAllowedError" ? "Permita o microfone para gravar." : err.message, true);
      reset();
    }
  });
  window.addEventListener("pagehide", reset);
  return reset;
}
