import React, { useEffect, useState } from 'react'
import { Layers } from 'lucide-react'
import { request } from '../api'
import { deliveryLabel, deliveryDescription } from '../overLabels'

function OverList({ matchId, cycle, innings, lastSeq, status }) {
  const [data, setData] = useState(null)
  const [error, setError] = useState('')
  const [retry, setRetry] = useState(0)
  useEffect(() => {
    let active = true
    request(`/matches/${encodeURIComponent(matchId)}/overs?cycle=${cycle}&innings=${innings}`)
      .then(value => { if (active) { setData(value); setError('') } })
      .catch(() => { if (active) setError('Could not refresh over summaries.') })
    return () => { active = false }
  }, [matchId, cycle, innings, lastSeq, status, retry])

  return <>
    {error && <p className="over-error" role="status">{error} <button className="text-button"
      onClick={() => setRetry(n => n + 1)}>Retry</button></p>}
    {!data && !error && <div className="empty">Loading overs…</div>}
    {data && !data.overs.length && <div className="empty">No deliveries in this innings yet.</div>}
    {data?.overs.map(over => <article className="over-row" key={over.over}>
      <div className="over-row-head">
        <div><strong>Over {over.over + 1}</strong>
          <div className="over-bowler">{over.bowlers.join(', ')}</div></div>
        <span className="over-total">{over.runs} runs · {over.wickets} wkts</span>
      </div>
      <div className="over-deliveries" aria-label={`Deliveries in over ${over.over + 1}`}>
        {over.deliveries.map(ball => <span key={ball.seq}
          className={'ball-badge ' + (ball.is_wicket ? 'wicket' : ball.extra_type ? 'extra' :
            ball.runs_batter === 6 ? 'six' : ball.runs_batter === 4 ? 'four' : 'normal')}
          title={deliveryDescription(ball)} aria-label={deliveryDescription(ball)}>
          {deliveryLabel(ball)}
        </span>)}
      </div>
      <div className="over-meta">{over.legal_balls}/6 legal balls · {over.extras} extras ·
        {' '}{over.status === 'complete' ? 'Complete' : over.status === 'ended' ? 'Innings ended' : 'In progress'}
      </div>
    </article>)}
  </>
}

export default function Overs({ match, status }) {
  const [selected, setSelected] = useState(null)
  const innings = selected || match?.current_innings || 1
  return <section className="card">
    <div className="card-heading">
      <div><div className="eyebrow">OVER BREAKDOWN</div><h2>Overs</h2></div>
      <span className="heading-icon"><Layers size={19}/></span>
    </div>
    <div className="over-controls">
      <label htmlFor="over-innings">Innings</label>
      <select id="over-innings" value={innings} onChange={e => setSelected(Number(e.target.value))}>
        <option value={1}>{match?.team_a || 'Team A'}</option>
        <option value={2}>{match?.team_b || 'Team B'}</option>
      </select>
    </div>
    {match && <OverList key={`${match.cycle}:${innings}`} matchId={match.id} cycle={match.cycle}
      innings={innings} lastSeq={match.last_seq} status={status}/>}
  </section>
}
