/**
 * Tests for converting microphone samples into 16 kHz PCM for live transcription.
 */
import { describe, expect, it } from 'vitest'
import { downsampleTo16Bit, joinPcm } from './pcm.js'

describe('pcm helpers', () => {
  it('keeps 16 kHz samples and converts them to 16-bit integers', () => {
    const pcm = downsampleTo16Bit(new Float32Array([0, 0.5, -0.5]), 16000)
    expect(pcm).toHaveLength(3)
    expect(pcm[1]).toBeGreaterThan(0)
    expect(pcm[2]).toBeLessThan(0)
  })

  it('downsamples a higher input rate to 16 kHz', () => {
    const input = new Float32Array(48000).fill(0.25)
    const pcm = downsampleTo16Bit(input, 48000)
    expect(pcm.length).toBe(16000)
  })

  it('joins PCM chunks in order', () => {
    const joined = joinPcm([new Int16Array([1, 2]), new Int16Array([3])])
    expect(Array.from(joined)).toEqual([1, 2, 3])
  })
})
