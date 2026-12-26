import React, { useEffect, useRef, useState } from 'react'
import {
  Activity, BarChart3, Check, ChevronRight, CircleHelp, Crosshair, Layers,
  Lock, LogIn, LogOut, MessageCircle, Mic, MicOff, Radio, Send, Sparkles, Target, Trophy, Wifi, X,
} from 'lucide-react'
import { request, readStorage, writeStorage } from './api'
import { useMatchWebSocket } from './hooks/useMatchWebSocket'
import { useVoiceInput } from './hooks/useVoiceInput'
import Overs from './components/Overs'

const MATCH = import.meta.env.VITE_DEMO_MATCH_ID || 'demo'
const BASE = '/matches/' + MATCH
const buckets = ['0-5', '6-10', '11+']

function Flag({ team }) {
  const india = team.toLowerCase() === 'india'
  const australia = team.toLowerCase() === 'australia'
  return <span className={'flag ' + (india ? 'india' : australia ? 'australia' : 'generic')} aria-label={team}>
    {india ? <svg viewBox="0 0 48 48" aria-hidden="true">
      <path fill="#f39840" d="M0 0h48v16H0z"/><path fill="#fff" d="M0 16h48v16H0z"/>
      <path fill="#148b55" d="M0 32h48v16H0z"/>
      <circle cx="24" cy="24" r="5" fill="none" stroke="#244c98" strokeWidth="1.5"/>
      <path d="M24 19v10m-5-5h10m-8.5-3.5 7 7m0-7-7 7" stroke="#244c98" strokeWidth=".8"/>
    </svg> : australia ? <svg viewBox="0 0 48 48" aria-hidden="true">
      <path fill="#183b82" d="M0 0h48v48H0z"/>
      <path d="M0 3l21 17M20 0 0 17" stroke="white" strokeWidth="4"/>
      <path d="M0 9h22M10 0v21" stroke="white" strokeWidth="7"/>
      <path d="M0 9h22M10 0v21" stroke="#d9404f" strokeWidth="3"/>
      <path fill="#fff" d="m32 8 1.4 3.6 3.8.3-3 2.5.9 3.8-3.1-2.1-3.2 2.1.9-3.8-3-2.5 3.8-.3zM19 28l1.3 3.1 3.4.3-2.6 2.2.8 3.3-2.9-1.8-2.8 1.8.8-3.3-2.6-2.2 3.4-.3zM37 29l1 2.7 2.8.2-2.2 1.9.7 2.7-2.3-1.5-2.4 1.5.7-2.7-2.1-1.9 2.8-.2z"/>
    </svg> : team.slice(0, 2).toUpperCase()}
  </span>
}

function FieldLines() {
  return <svg className="field-lines" viewBox="0 0 500 320" fill="none" aria-hidden="true">
    <g stroke="currentColor" strokeWidth="1.2">
      <ellipse cx="278" cy="166" rx="232" ry="140" transform="rotate(-17 278 166)"/>
      <ellipse cx="278" cy="166" rx="204" ry="119" transform="rotate(-17 278 166)"/>
      <ellipse cx="278" cy="166" rx="173" ry="98" transform="rotate(-17 278 166)"/>
      <ellipse cx="278" cy="166" rx="137" ry="76" transform="rotate(-17 278 166)"/>
      <path d="M65 229 489 99M113 63l321 210M234 36l90 259M40 152l450 36"/>
      <path d="m248 142 63-19 20 54-64 19z" strokeWidth="2"/>
    </g>
  </svg>
}

function Logo() {
  return <span className="brand-mark" aria-hidden="true">
    <svg viewBox="0 0 36 36" fill="none">
      <path d="M7 7v22h5V19l9 10h7L17 17 28 7h-7l-9 9V7z" fill="currentColor"/>
    </svg>
  </span>
}

function Hero({ match, status }) {
  const card = match?.scorecard
  const innings = card?.innings || 1
  const teams = match ? [match.team_a, match.team_b] : ['India', 'Australia']
  const label = status === 'connected' ? 'Live connection' : status === 'reconnecting' ? 'Reconnecting' : 'Connecting'
  const totalBalls = (match?.format_overs || 20) * 6
  const runsNeeded = innings === 2 && card?.target ? Math.max(0, card.target - card.runs) : null
  const ballsLeft = innings === 2 ? Math.max(0, totalBalls - (card?.legal_balls || 0)) : null
  if (!match) {
    return <section className="hero hero-skeleton" aria-label="Loading match scoreboard" aria-busy="true">
      <div className="hero-content">
        <div className="skeleton-bar short"/>
        <div className="skeleton-bar title"/>
        <div className="skeleton-scores"><div className="skeleton-block"/><div className="skeleton-block"/></div>
        <div className="skeleton-bar wide"/>
      </div>
    </section>
  }
  return <section className="hero" aria-label="Match scoreboard" aria-live="polite">
    <FieldLines />
    <div className="hero-content">
      <div className="hero-top">
        <span className="live-tag"><i /> {match.status === 'completed' ? 'Full time' : 'Live match'}</span>
        <span className="format-tag">{match.format_overs || 20} OVER · T20</span>
      </div>
      <h1>{match.title || 'India vs Australia · T20 Live'}</h1>
      <div className="team-scores">
        {teams.map((team, i) => {
          const batting = innings === i + 1
          const score = batting ? card : i === 0 && innings === 2 && card?.target ? { runs: card.target - 1 } : null
          return <div className={'team-score ' + (batting ? 'batting' : '')} key={team}>
            <Flag team={team}/>
            <div><div className="team-name">{team}</div>
              <div className="score-number">{score ? <>{score.runs}{batting && <span>/{score.wickets}</span>}</> : '—'}</div>
              <div className="score-caption">{batting ? `${card?.overs || '0.0'} overs · batting` : score ? 'Innings complete' : 'Yet to bat'}</div>
            </div>
          </div>
        })}
      </div>
      {runsNeeded !== null && match.status === 'live' && (
        <p className="target-strip">
          Target <b>{card.target}</b> · {runsNeeded === 0 ? 'Target reached' : `Need ${runsNeeded} off ${ballsLeft} ball${ballsLeft === 1 ? '' : 's'}`}
        </p>
      )}
      <div className="hero-stats">
        <span><Activity size={16}/> <b>{card?.run_rate ?? '—'}</b> run rate</span>
        <span><Crosshair size={16}/> Innings <b>{innings}</b></span>
        <span className="connection"><Wifi size={16}/> {label}</span>
      </div>
      {card?.next_batter && <div className="players-strip">
        <span>At the crease <b>{card.next_batter}* · {card.next_non_striker}</b></span>
        {card.next_bowler && <span>Bowling <b>{card.next_bowler}</b></span>}
      </div>}
    </div>
  </section>
}

function BallBadge({ ball }) {
  const label = ball.is_wicket ? 'W' : ball.extra_type === 'wide' ? 'Wd' :
    ball.extra_type === 'noball' ? 'Nb' : ball.extra_type ? `+${ball.runs_extras}` : ball.runs_batter
  const tone = ball.is_wicket ? 'wicket' : ball.runs_batter === 6 ? 'six' :
    ball.runs_batter === 4 ? 'four' : ball.extra_type ? 'extra' : 'normal'
  return <span className={'ball-badge ' + tone}>{label}</span>
}

function Feed({ balls, status }) {
  const recent = balls.slice(0, 6).reverse()
  return <section className="card feed-card">
    <div className="card-heading">
      <div><div className="eyebrow">DELIVERY TRACKER</div><h2>Ball-by-ball</h2></div>
      <span className="heading-icon"><Radio size={19}/></span>
    </div>
    <div className="recent-strip"><span>Recent balls</span><div className="recent-balls">
      {recent.length ? recent.map(b => <BallBadge key={b.seq} ball={b}/>) :
        <span className="muted">Waiting for deliveries</span>}
    </div></div>
    <div className="feed-list" aria-live="polite" aria-relevant="additions text">
      {balls.length ? balls.map(b => <article className="feed-row" key={b.seq}>
        <div className="over-label">{b.over}.{b.ball_in_over}<small>over</small></div>
        <BallBadge ball={b}/>
        <div className="feed-text"><strong>{b.batter} <span>· {b.bowler}</span></strong>
          {b.commentary ? <p>{b.commentary}</p> :
            <p className="commentary-pending" aria-label="Commentary loading">Generating commentary…</p>}</div>
      </article>) : <div className="empty">{status === 'connected' ? 'Waiting for the first delivery.' : 'Connecting to the live feed…'}</div>}
    </div>
  </section>
}

function Scorecard({ card }) {
  const extras = card?.extras
  const totalExtras = extras ? extras.wide + extras.noball + extras.bye + extras.legbye : 0
  return <section className="card">
    <div className="card-heading"><div><div className="eyebrow">MATCH DATA</div><h2>Scorecard</h2></div>
      <span className="heading-icon"><BarChart3 size={19}/></span></div>
    <div className="table-wrap"><h3>Batting</h3><table><thead><tr><th>Player</th><th>R</th><th>B</th><th>4s</th><th>6s</th><th>SR</th></tr></thead>
      <tbody>{card?.batting?.map(b => <tr key={b.name}><td>{b.name}{b.out && ' · out'}</td><td>{b.runs}</td><td>{b.balls}</td><td>{b.fours}</td><td>{b.sixes}</td><td>{b.strike_rate}</td></tr>)}</tbody></table>
      {!card?.batting?.length && <p className="muted">No batting figures yet.</p>}
      {extras && <p className="extras-line"><b>Extras: {totalExtras}</b> (w {extras.wide}, nb {extras.noball}, b {extras.bye}, lb {extras.legbye})</p>}
      <h3>Bowling</h3><table><thead><tr><th>Player</th><th>O</th><th>R</th><th>W</th><th>Econ</th></tr></thead>
        <tbody>{card?.bowling?.map(b => <tr key={b.name}><td>{b.name}</td><td>{b.overs}</td><td>{b.runs}</td><td>{b.wickets}</td><td>{b.economy}</td></tr>)}</tbody></table>
    </div>
  </section>
}

function Leaderboard({ board }) {
  return <section className="card">
    <div className="card-heading"><div><div className="eyebrow">FAN COMPETITION</div><h2>Leaderboard</h2></div>
      <span className="heading-icon"><Trophy size={19}/></span></div>
    {board.length ? board.map(row => <div className="board-row" key={row.user_id}>
      <span className="rank">#{row.rank}</span><strong>{row.name}</strong>
      <span className="pred-count">{row.predictions_count} pred{row.predictions_count === 1 ? '' : 's'}</span>
      <b>{row.points} pts</b>
    </div>) : <div className="empty">Scores appear after predictions are settled.</div>}
  </section>
}

function PanelTitle({ icon, eyebrow, title }) {
  return <div className="panel-title"><span className="panel-icon">{icon}</span>
    <div><div className="eyebrow">{eyebrow}</div><h2>{title}</h2></div></div>
}

function Predictions({ match, balls, auth, onLogin }) {
  const [message, setMessage] = useState('')
  const [busy, setBusy] = useState(false)
  const [mine, setMine] = useState([])
  const started = balls.some(b => b.cycle === match?.cycle && b.innings === match?.current_innings && b.over === match?.current_over)
  const over = (match?.current_over || 0) + (started ? 1 : 0)
  const locked = !match || match.status !== 'live' || over >= match.format_overs
  const submitted = mine.find(p => p.innings === match?.current_innings && p.over === over && p.cycle === match?.cycle)
  const earned = mine.reduce((sum, p) => sum + (p.points_awarded || 0), 0)
  const recentMine = mine.filter(p => p.status === 'scored').slice(0, 3)
  useEffect(() => {
    if (!auth?.token) { setMine([]); return }
    let active = true
    request(BASE + '/predictions/me', { token: auth.token }).then(d => { if (active) setMine(d.predictions) }).catch(() => {})
    return () => { active = false }
  }, [auth?.token, match?.cycle, match?.current_innings, match?.current_over, match?.status])
  async function submit(bucket) {
    if (!auth) { onLogin(); return }
    setBusy(true); setMessage('')
    try {
      const p = await request(BASE + '/predictions', { token: auth.token, body: { innings: match.current_innings, over, bucket } })
      setMine(prev => [p, ...prev]); setMessage('Prediction saved.')
    } catch (e) { setMessage(e.message) } finally { setBusy(false) }
  }
  return <section className="card side-card">
    <PanelTitle icon={<Target size={20}/>} eyebrow="FAN CHALLENGE" title="Over prediction"/>
    <p className="panel-copy">
      {locked ? <span className="lock-label"><Lock size={14}/> Predictions locked</span> : `How many runs in over ${over + 1}?`}
    </p>
    <div className="bucket-buttons">{buckets.map(b => <button key={b} disabled={locked || busy || !!submitted} onClick={() => submit(b)}>
      {locked && <Lock size={13}/>} {submitted?.bucket === b && <Check size={14}/>} {b}
    </button>)}</div>
    <div className="panel-note">{submitted ? `Prediction submitted (${submitted.bucket})` : auth ? 'Exact 10 pts · Adjacent 3 pts' :
      <button className="text-button" onClick={onLogin}>Sign in to predict <ChevronRight size={14}/></button>}</div>
    {auth && recentMine.length > 0 && <div className="pred-summary">
      <span>Your score: <b>{earned} pts</b></span>
      <span className="muted">{recentMine.map(p => `Ov ${p.over + 1}: +${p.points_awarded}`).join(' · ')}</span>
    </div>}
    {message && <p className="inline-message" role="status">{message}</p>}
  </section>
}

function Chat({ messages, setMessages, auth, onLogin }) {
  const [text, setText] = useState('')
  const [error, setError] = useState(null)
  const [busy, setBusy] = useState(false)
  const list = useRef(null)
  useEffect(() => { if (list.current) list.current.scrollTop = list.current.scrollHeight }, [messages])
  async function send(e) {
    e.preventDefault()
    if (!auth) { onLogin(); return }
    if (!text.trim()) return
    setBusy(true); setError(null)
    try {
      const msg = await request(BASE + '/chat', { token: auth.token, body: { text } })
      setMessages(prev => mergeChat(prev, [msg])); setText('')
    } catch (e) { setError({ message: e.message, status: e.status }) } finally { setBusy(false) }
  }
  return <section className="card side-card">
    <PanelTitle icon={<MessageCircle size={20}/>} eyebrow="MATCH COMMUNITY" title="Fan chat"/>
    <div className="chat-list" ref={list} aria-live="polite">
      {messages.length ? messages.map(m => <div className="chat-message" key={m.id}><b>{m.user_name}</b><p>{m.text}</p></div>) :
        <p className="muted">Be the first to cheer!</p>}
    </div>
    <form className="chat-form" onSubmit={send}>
      <input aria-label="Chat message" placeholder={auth ? 'Write a message…' : 'Sign in to chat'} value={text} maxLength={500}
        onChange={e => setText(e.target.value)} />
      <button className="icon-button" disabled={busy || (!!auth && !text.trim())} aria-label="Send message"><Send size={17}/></button>
    </form>
    {error && <p className={'inline-message' + (error.status === 429 ? ' warning' : '')} role="alert">{error.message}</p>}
  </section>
}

function mergeChat(a, b) {
  return [...new Map([...a, ...b].map(m => [m.id, m])).values()].sort((x, y) => x.id - y.id).slice(-100)
}

function Ask() {
  const [question, setQuestion] = useState('')
  const [answer, setAnswer] = useState('')
  const [busy, setBusy] = useState(false)
  async function ask(q) {
    if (!q.trim()) return
    setQuestion(q); setBusy(true); setAnswer('')
    try { setAnswer((await request(BASE + '/ask', { body: { question: q } })).answer) }
    catch (e) { setAnswer(e.message) } finally { setBusy(false) }
  }
  const voice = useVoiceInput(transcript => ask(transcript))
  return <section className="card side-card">
    <PanelTitle icon={<Sparkles size={20}/>} eyebrow="VERIFIED MATCH DATA" title="Ask the match"/>
    <p className="panel-copy">Ask about the live innings or a saved demo cycle.</p>
    <div className="quick-asks">{['Top scorer?', 'Current run rate?', 'Who won the previous cycle?', 'Highest scoring over?'].map(q =>
      <button key={q} disabled={busy} onClick={() => ask(q)}>{q}</button>)}</div>
    <form className="chat-form" onSubmit={e => { e.preventDefault(); ask(question) }}>
      <input aria-label="Ask about the match" placeholder={voice.listening ? 'Listening…' : 'Ask a question…'} value={question} maxLength={300}
        onChange={e => setQuestion(e.target.value)} />
      {voice.supported && (
        <button type="button" className={'icon-button mic-button' + (voice.listening ? ' listening' : '')}
          disabled={busy} onClick={voice.start} aria-label={voice.listening ? 'Stop listening' : 'Ask by voice'}>
          {voice.listening ? <MicOff size={17}/> : <Mic size={17}/>}
        </button>
      )}
      <button className="icon-button" disabled={busy || !question.trim()} aria-label="Ask question"><ChevronRight size={19}/></button>
    </form>
    <p className="answer" role="status">{busy ? 'Checking match data…' : answer}</p>
  </section>
}

function AuthModal({ onClose, onAuth }) {
  const [mode, setMode] = useState('login')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  async function submit(e) {
    e.preventDefault(); setError(''); setBusy(true)
    const data = Object.fromEntries(new FormData(e.currentTarget))
    try { onAuth(await request('/auth/' + mode, { body: data })) }
    catch (e) { setError(e.message) } finally { setBusy(false) }
  }
  useEffect(() => {
    const key = e => { if (e.key === 'Escape') onClose() }
    window.addEventListener('keydown', key)
    return () => window.removeEventListener('keydown', key)
  }, [onClose])
  return <div className="modal-backdrop" onMouseDown={onClose}>
    <div className="modal" role="dialog" aria-modal="true" aria-labelledby="auth-title" onMouseDown={e => e.stopPropagation()}>
      <button className="close-button" aria-label="Close" onClick={onClose}><X size={20}/></button>
      <div className="eyebrow">KRIKBUZZ LIVE</div><h2 id="auth-title">{mode === 'login' ? 'Sign in' : 'Create an account'}</h2>
      <form className="auth-form" onSubmit={submit}>
        {mode === 'signup' && <label>Name<input autoFocus name="name" required maxLength={120}/></label>}
        <label>Email<input autoFocus={mode === 'login'} type="email" name="email" required/></label>
        <label>Password<input type="password" name="password" required minLength={mode === 'signup' ? 8 : 1} maxLength={72}
          autoComplete={mode === 'signup' ? 'new-password' : 'current-password'}/></label>
        {error && <p className="inline-message" role="alert">{error}</p>}
        <button className="primary-button" disabled={busy}>{busy ? 'Please wait…' : mode === 'login' ? 'Sign in' : 'Create account'}</button>
      </form>
      <button className="text-button" onClick={() => { setMode(mode === 'login' ? 'signup' : 'login'); setError('') }}>
        {mode === 'login' ? 'New here? Create an account' : 'Already registered? Sign in'}
      </button>
    </div>
  </div>
}

export default function App() {
  const [auth, setAuth] = useState(() => readStorage('krikbuzz:auth', null))
  const [modal, setModal] = useState(false)
  const [tab, setTab] = useState('Live feed')
  const [messages, setMessages] = useState([])
  const [board, setBoard] = useState([])
  const [summaries, setSummaries] = useState([])
  const { match, balls, status, error } = useMatchWebSocket(MATCH, event => {
    if (event.type === 'chat') setMessages(prev => mergeChat(prev, [event]))
    if (event.type === 'leaderboard_update') setBoard(event.leaderboard)
    if (event.type === 'innings_summary') setSummaries(prev => [...prev.filter(s => s.cycle !== event.cycle || s.innings !== event.innings), event])
  })
  useEffect(() => {
    if (auth?.token) request('/auth/me', { token: auth.token }).catch(() => {
      setAuth(null); writeStorage('krikbuzz:auth', null)
    })
  }, [])
  useEffect(() => {
    if (status !== 'connected') return
    request(BASE + '/chat').then(d => setMessages(prev => mergeChat(d.messages, prev))).catch(() => {})
    request(BASE + '/leaderboard').then(d => setBoard(d.leaderboard)).catch(() => {})
    request(BASE + '/summaries').then(d => setSummaries(prev => [
      ...new Map([...d.summaries, ...prev].map(s => [s.cycle + ':' + s.innings, s])).values(),
    ])).catch(() => {})
  }, [status, match?.cycle])
  function login(value) { setAuth(value); writeStorage('krikbuzz:auth', value); setModal(false) }
  function logout() { setAuth(null); writeStorage('krikbuzz:auth', null) }
  const openLogin = () => setModal(true)
  return <>
    <header className="site-header"><div className="header-inner">
      <a className="brand" href="#" aria-label="Krikbuzz Live home"><Logo/><span>Krikbuzz <em>Live</em></span></a>
      {match?.scorecard && <div className="header-score" aria-hidden="true">
        <b>{match.current_innings === 1 ? match.team_a : match.team_b}</b> {match.scorecard.runs}/{match.scorecard.wickets} <span>({match.scorecard.overs})</span>
      </div>}
      <div className="header-right">{auth ? <><span className="user-name">{auth.user?.name}</span>
        <button className="header-button" onClick={logout}><LogOut size={16}/> Sign out</button></> :
        <button className="header-button" onClick={openLogin}><LogIn size={16}/> Sign in</button>}</div>
    </div></header>
    <main className="page">
      <div className="breadcrumb"><span>Cricket</span><ChevronRight size={14}/><span>Match center</span></div>
      <Hero match={match} status={status}/>
      {error && <p className="offline-banner" role="status">{error} Showing saved data when available.</p>}
      <nav className="tabs" aria-label="Match views">
        {[['Live feed', Radio], ['Scorecard', BarChart3], ['Overs', Layers], ['Leaderboard', Trophy]].map(([name, Icon]) =>
          <button key={name} className={tab === name ? 'active' : ''} aria-current={tab === name ? 'page' : undefined}
            onClick={() => setTab(name)}><Icon size={17}/>{name}</button>)}
      </nav>
      <div className="content-grid">
        <div className="main-column">
          {tab === 'Live feed' && <Feed balls={balls} status={status}/>}
          {tab === 'Scorecard' && <Scorecard card={match?.scorecard}/>}
          {tab === 'Overs' && <Overs key={match?.cycle || 'loading'} match={match} status={status}/>}
          {tab === 'Leaderboard' && <Leaderboard board={board}/>}
          {summaries.filter(s => s.cycle === match?.cycle).map(s => <section className="card summary" key={s.innings}>
            <div className="eyebrow">INNINGS {s.innings}</div><h2>Innings highlights</h2>
            <ul>{s.highlights.map((h, i) => <li key={i}>{h}</li>)}</ul>
          </section>)}
        </div>
        <aside className="side-column">
          <Predictions match={match} balls={balls} auth={auth} onLogin={openLogin}/>
          <Chat messages={messages} setMessages={setMessages} auth={auth} onLogin={openLogin}/>
          <Ask/>
        </aside>
      </div>
      <footer><CircleHelp size={15}/> Krikbuzz Live · Demo match center</footer>
    </main>
    {modal && <AuthModal onClose={() => setModal(false)} onAuth={login}/>}
  </>
}
