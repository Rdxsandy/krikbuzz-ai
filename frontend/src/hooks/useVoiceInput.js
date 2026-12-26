import { useCallback, useEffect, useRef, useState } from 'react'

export function useVoiceInput(onTranscript) {
  const recognitionRef = useRef(null)
  const callbackRef = useRef(onTranscript)
  callbackRef.current = onTranscript

  const SpeechRecognition =
    typeof window !== 'undefined' ? window.SpeechRecognition || window.webkitSpeechRecognition : null
  const supported = Boolean(SpeechRecognition)
  const [listening, setListening] = useState(false)

  useEffect(() => {
    return () => {
      if (recognitionRef.current) {
        try { recognitionRef.current.stop() } catch { /* Already stopped. */ }
      }
    }
  }, [])

  const stop = useCallback(() => {
    if (recognitionRef.current) {
      try { recognitionRef.current.stop() } catch { /* Already stopped. */ }
    }
    setListening(false)
  }, [])

  const start = useCallback(() => {
    if (!SpeechRecognition) return
    if (listening) { stop(); return }
    const recognition = new SpeechRecognition()
    recognition.lang = 'en-US'
    recognition.interimResults = false
    recognition.maxAlternatives = 1
    recognition.onresult = (event) => {
      const transcript = event.results?.[0]?.[0]?.transcript?.trim()
      if (transcript) callbackRef.current?.(transcript)
    }
    recognition.onerror = () => setListening(false)
    recognition.onend = () => setListening(false)
    recognitionRef.current = recognition
    setListening(true)
    try {
      recognition.start()
    } catch {
      setListening(false)
    }
  }, [SpeechRecognition, listening, stop])

  return { supported, listening, start, stop }
}
