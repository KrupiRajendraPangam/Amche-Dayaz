/**
 * Convert microphone audio to 16 kHz mono PCM for Saaras realtime streaming.
 */
export function downsampleTo16Bit(float32, inputRate, targetRate = 16000) {
  if (!float32?.length) return new Int16Array(0)

  const ratio = inputRate / targetRate
  const length = Math.max(1, Math.floor(float32.length / ratio))
  const pcm = new Int16Array(length)

  for (let index = 0; index < length; index += 1) {
    const sample = float32[Math.min(float32.length - 1, Math.floor(index * ratio))]
    const clipped = Math.max(-1, Math.min(1, sample))
    pcm[index] = clipped < 0 ? clipped * 0x8000 : clipped * 0x7fff
  }

  return pcm
}

export function joinPcm(chunks) {
  const total = chunks.reduce((sum, chunk) => sum + chunk.length, 0)
  const joined = new Int16Array(total)
  let offset = 0
  for (const chunk of chunks) {
    joined.set(chunk, offset)
    offset += chunk.length
  }
  return joined
}
