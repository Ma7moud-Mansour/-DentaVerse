// Collects microphone samples into 40 ms frames for src/voice.js.
class VoiceCapture extends AudioWorkletProcessor {
  constructor() {
    super();
    this.frame = new Float32Array(640);
    this.used = 0;
  }
  process([input]) {
    const samples = input[0];
    if (!samples) return true;
    for (let i = 0; i < samples.length; i++) {
      this.frame[this.used++] = samples[i];
      if (this.used === this.frame.length) {
        this.port.postMessage(this.frame.slice());
        this.used = 0;
      }
    }
    return true;
  }
}
registerProcessor("voice-capture", VoiceCapture);
