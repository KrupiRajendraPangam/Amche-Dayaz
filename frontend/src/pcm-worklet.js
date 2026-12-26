/**
 * AudioWorklet that copies microphone samples to the recorder page for live transcription.
 */
class PcmCaptureProcessor extends AudioWorkletProcessor {
  process(inputs) {
    const channel = inputs[0]?.[0]
    if (channel?.length) {
      this.port.postMessage(channel)
    }
    return true
  }
}

registerProcessor('pcm-capture', PcmCaptureProcessor)
