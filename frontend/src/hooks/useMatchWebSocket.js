import { useEffect, useRef, useState } from 'react'
import { request, readStorage, writeStorage, WS } from '../api'

export function useMatchWebSocket(matchId, onEvent) {
  const [match, setMatch] = useState(null)
  const [balls, setBalls] = useState([])
  const [status, setStatus] = useState('connecting')
  const eventHandler = useRef(onEvent)
  eventHandler.current = onEvent
  const [error, setError] = useState('')
  const seq = useRef(0)
  const matchRef = useRef(null)
  const ballsRef = useRef([])

  useEffect(() => {
    let stopped = false, socket, timer, retries = 0
    const key = 'krikbuzz:match:' + matchId
    const save = () => writeStorage(key, { match: matchRef.current, balls: ballsRef.current, seq: seq.current })
    const updateMatch = (value) => {
      if (!matchRef.current || (value.last_seq >= matchRef.current.last_seq && value.cycle >= matchRef.current.cycle)) {
        matchRef.current = value
        setMatch(value)
      }
    }
    const retry = () => {
      if (stopped) return
      setStatus('reconnecting')
      clearTimeout(timer)
      timer = setTimeout(connect, Math.min(1000 * 2 ** retries++, 10000))
    }
    async function connect() {
      try {
        const latest = await request('/matches/' + encodeURIComponent(matchId))
        if (stopped) return
        if (!matchRef.current) {
          const cache = readStorage(key, null)
          if (cache && cache.seq <= latest.last_seq && cache.match?.id === matchId) {
            seq.current = cache.seq
            ballsRef.current = Array.isArray(cache.balls) ? cache.balls : []
          } else {
            // A new viewer hydrates recent deliveries in one batch instead of bursting 30 WS frames.
            const startSince = Math.max(0, latest.last_seq - 30)
            const initial = await request('/matches/' + encodeURIComponent(matchId) + '/balls?since=' + startSince)
            if (stopped) return
            const initialBalls = Array.isArray(initial.balls) ? initial.balls : []
            if (initialBalls.length) {
              seq.current = initialBalls[initialBalls.length - 1].seq
              ballsRef.current = initialBalls.slice().reverse().slice(0, 100)
            } else {
              seq.current = startSince
              ballsRef.current = []
            }
          }
          setBalls(ballsRef.current)
        }
        if (seq.current > latest.last_seq || matchRef.current?.last_seq > latest.last_seq) {
          seq.current = Math.max(0, latest.last_seq - 30)
          ballsRef.current = []
          setBalls([])
          matchRef.current = null
        }
        updateMatch(latest)
        if (ballsRef.current.length) save()
        setError('')
        socket = new WebSocket(WS + '/ws?matchId=' + encodeURIComponent(matchId) + '&since=' + seq.current)
        socket.onopen = () => { if (!stopped) { setStatus('connected'); retries = 0 } }
        socket.onmessage = ({ data }) => {
          if (stopped) return
          let msg
          try { msg = JSON.parse(data) } catch { return }
          if (msg.type === 'ball') {
            if (msg.seq <= seq.current) return
            if (msg.seq !== seq.current + 1) {
              socket.close()
              return
            }
            seq.current = msg.seq
            ballsRef.current = [msg, ...ballsRef.current].slice(0, 100)
            setBalls(ballsRef.current)
            if (matchRef.current && msg.seq > matchRef.current.last_seq) {
              updateMatch({ ...matchRef.current, last_seq: msg.seq, cycle: msg.cycle,
                current_innings: msg.innings, current_over: Math.floor(msg.scorecard.legal_balls / 6),
                scorecard: msg.scorecard })
              request('/matches/' + encodeURIComponent(matchId)).then((m) => {
                if (!stopped) { updateMatch(m); save() }
              }).catch(() => {})
            }
            save()
          } else if (msg.type === 'match_state') {
            updateMatch(msg.match)
            save()
          } else if (msg.type === 'commentary_update') {
            ballsRef.current = ballsRef.current.map(b => b.seq === msg.seq ? { ...b, commentary: msg.commentary } : b)
            setBalls(ballsRef.current)
            save()
          } else {
            eventHandler.current?.(msg)
          }
        }
        socket.onclose = retry
        socket.onerror = () => socket.close()
      } catch {
        if (stopped) return
        const cached = readStorage(key, null)
        if (!matchRef.current && cached?.match?.id === matchId) {
          matchRef.current = cached.match
          seq.current = cached.seq
          ballsRef.current = cached.balls || []
          setMatch(cached.match)
          setBalls(ballsRef.current)
        }
        setError('Unable to reach the match server.')
        retry()
      }
    }
    connect()
    return () => {
      stopped = true
      clearTimeout(timer)
      if (socket) { socket.onclose = null; socket.close() }
    }
  }, [matchId])

  return { match, balls, status, error }
}
