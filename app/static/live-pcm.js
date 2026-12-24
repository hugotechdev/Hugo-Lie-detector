// AudioWorklet: mono 24 kHz little-endian PCM16, 100 ms transferable packets.
// Weighted averaging resamples arbitrary browser input rates without frame-boundary gaps.
class HldPCMProcessor extends AudioWorkletProcessor {
  constructor() {
    super();
    this.ratio = sampleRate / 24000;
    this.acc = 0;
    this.weight = 0;
    this.offset = 0;
    this.packet = new ArrayBuffer(4800);
    this.view = new DataView(this.packet);
    this.closed = false;
    this.port.onmessage = e => {
      if (e.data?.type === 'flush' && !this.closed) {
        this.closed = true;
        if (this.offset) {
          const tail = this.packet.slice(0, this.offset);
          this.port.postMessage(tail, [tail]);
        }
        this.port.postMessage({
          type: 'flushed'
        });
      }
    };
  }
  emit(value) {
    const x = Math.max(-1, Math.min(1, value));
    this.view.setInt16(this.offset, Math.round(x * (x < 0 ? 32768 : 32767)), true);
    this.offset += 2;
    if (this.offset === 4800) {
      this.port.postMessage(this.packet, [this.packet]);
      this.packet = new ArrayBuffer(4800);
      this.view = new DataView(this.packet);
      this.offset = 0;
    }
  }
  process(inputs) {
    if (this.closed) return false;
    const channels = inputs[0];
    if (!channels?.length) return true;
    const count = channels[0].length;
    for (let i = 0; i < count; i++) {
      let v = 0;
      for (const ch of channels) v += ch[i] || 0;
      v /= channels.length;
      let rem = 1;
      while (rem > 1e-8) {
        const take = Math.min(rem, this.ratio - this.weight);
        this.acc += v * take;
        this.weight += take;
        rem -= take;
        if (this.weight > this.ratio - 1e-8) {
          this.emit(this.acc / this.ratio);
          this.acc = 0;
          this.weight = 0;
        }
      }
    }
    return true;
  }
}
registerProcessor('hld-pcm', HldPCMProcessor);
