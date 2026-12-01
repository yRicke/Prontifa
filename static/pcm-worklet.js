"use strict";

class MicrophonePCM extends AudioWorkletProcessor {
  constructor() {
    super();
    this.buffer = new Uint8Array(Math.round(sampleRate / 10) * 2);
    this.view = new DataView(this.buffer.buffer);
    this.offset = 0;
    this.stopping = false;
    this.port.onmessage = () => {
      this.stopping = true;
      this.flush();
      this.port.postMessage(null);
    };
  }

  flush() {
    if (!this.offset) return;
    const data = this.buffer.slice(0, this.offset);
    this.port.postMessage(data, [data.buffer]);
    this.offset = 0;
  }

  process(inputs) {
    const samples = inputs[0][0];
    if (!samples || this.stopping) return true;
    for (const sample of samples) {
      const value = Math.min(1, Math.max(-1, sample));
      this.view.setInt16(this.offset, value * (value < 0 ? 32768 : 32767), true);
      this.offset += 2;
      if (this.offset === this.buffer.length) this.flush();
    }
    return true;
  }
}

registerProcessor("microphone-pcm", MicrophonePCM);
