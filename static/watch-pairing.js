"use strict";

const existingMode = document.getElementById("pairing-existing");
existingMode?.addEventListener("click", () => document.getElementById("pairing-code").focus());

const automaticPairing = document.getElementById("pairing-auto");
if (automaticPairing) {
  const status = document.getElementById("pairing-status");
  const modeForm = document.getElementById("pairing-existing-mode");
  const waitMessage = status.textContent;
  let active = true;
  let checking = false;
  let timer;

  function stopChecking() {
    active = false;
    clearTimeout(timer);
  }

  async function checkRegistration() {
    if (!active || checking) return;
    clearTimeout(timer);
    checking = true;
    try {
      const response = await fetch(automaticPairing.dataset.checkUrl, { cache: "no-store" });
      if (!response.ok) throw new Error();
      const result = await response.json();
      if (!active) return;
      if (result.paired) {
        stopChecking();
        window.location.replace(automaticPairing.action);
        return;
      }
      if (result.ready) {
        stopChecking();
        automaticPairing.requestSubmit();
        return;
      }
      if (result.expired) {
        stopChecking();
        document.getElementById("pairing-suggestion").classList.add("hidden");
        document.getElementById("pairing-instructions").classList.add("hidden");
        modeForm.hidden = true;
        status.textContent = "O código mudou. Reabra o relógio pelo link do CEO.";
        return;
      }
      if (status.textContent !== waitMessage) status.textContent = waitMessage;
    } catch {
      if (active && status.textContent !== "Reconectando…") status.textContent = "Reconectando…";
    } finally {
      checking = false;
      if (active) timer = setTimeout(checkRegistration, 1500);
    }
  }

  modeForm.addEventListener("submit", stopChecking);
  document.addEventListener("visibilitychange", () => { if (!document.hidden) checkRegistration(); });
  window.addEventListener("pagehide", stopChecking);
  window.addEventListener("pageshow", (event) => { if (event.persisted) window.location.reload(); });
  checkRegistration();
}
