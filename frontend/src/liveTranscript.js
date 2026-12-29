/**
 * Browser WebSocket client for live Saaras transcription through the FastAPI backend.
 */
import workletUrl from './pcm-worklet.js?url'
import { downsampleTo16Bit, joinPcm } from './pcm.js'
import { readFamilySession } from './family.js'

const TARGET_RATE = 16000
const SAMPLES_PER_CHUNK = 1600 // 100 ms at 16 kHz

function liveSocketUrl(languageCode) {
  const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:'
  return `${protocol}//${window.location.host}/api/live-transcribe?language_code=${encodeURIComponent(languageCode)}`
}

export function createLiveTranscriptSession({ languageCode, onEvent }) {
  let socket = null
  let audioContext = null
  let workletNode = null
  let sourceNode = null
  let muteNode = null
  let pending = []
  let pendingCount = 0
  let closed = false

  function sendPending(force = false) {
    if (!socket || socket.readyState !== WebSocket.OPEN) return
    if (!force && pendingCount < SAMPLES_PER_CHUNK) return
    if (!pendingCount) return
    const pcm = joinPcm(pending)
    pending = []
    pendingCount = 0
    socket.send(pcm.buffer)
  }

  async function startCapture(stream) {
    audioContext = new AudioContext()
    sourceNode = audioContext.createMediaStreamSource(stream)
    muteNode = audioContext.createGain()
    muteNode.gain.value = 0

    try {
      await audioContext.audioWorklet.addModule(workletUrl)
      workletNode = new AudioWorkletNode(audioContext, 'pcm-capture')
      workletNode.port.onmessage = (event) => {
        const pcm = downsampleTo16Bit(event.data, audioContext.sampleRate, TARGET_RATE)
        pending.push(pcm)
        pendingCount += pcm.length
        sendPending()
      }
      sourceNode.connect(workletNode)
      workletNode.connect(muteNode)
    } catch {
      const processor = audioContext.createScriptProcessor(4096, 1, 1)
      processor.onaudioprocess = (event) => {
        const pcm = downsampleTo16Bit(event.inputBuffer.getChannelData(0), audioContext.sampleRate, TARGET_RATE)
        pending.push(pcm)
        pendingCount += pcm.length
        sendPending()
      }
      workletNode = processor
      sourceNode.connect(processor)
      processor.connect(muteNode)
    }

    muteNode.connect(audioContext.destination)
  }

  async function start(stream) {
    socket = new WebSocket(liveSocketUrl(languageCode))
    socket.binaryType = 'arraybuffer'

    await new Promise((resolve, reject) => {
      socket.onopen = () => {
        socket.send(JSON.stringify({ type: 'auth', token: readFamilySession()?.token || '' }))
        resolve()
      }
      socket.onerror = () => reject(new Error('Live transcript connection failed.'))
    })

    socket.onmessage = (event) => {
      try {
        onEvent(JSON.parse(event.data))
      } catch {
        onEvent({ type: 'error', message: 'Live transcript returned an unreadable message.' })
      }
    }

    await startCapture(stream)
  }

  async function stop() {
    if (closed) return
    closed = true
    sendPending(true)

    workletNode?.disconnect()
    sourceNode?.disconnect()
    muteNode?.disconnect()
    if (audioContext && audioContext.state !== 'closed') {
      await audioContext.close()
    }

    if (socket && socket.readyState === WebSocket.OPEN) {
      socket.send(JSON.stringify({ type: 'end' }))
      await new Promise((resolve) => {
        const timer = setTimeout(resolve, 1500)
        socket.addEventListener('close', () => {
          clearTimeout(timer)
          resolve()
        })
      })
      if (socket.readyState === WebSocket.OPEN) socket.close()
    } else {
      socket?.close()
    }
  }

  return { start, stop }
}
