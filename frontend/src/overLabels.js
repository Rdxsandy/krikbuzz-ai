export function deliveryLabel(ball) {
  if (ball.is_wicket) {
    const runs = ball.runs_batter + ball.runs_extras
    return runs ? `W+${runs}` : 'W'
  }
  if (ball.extra_type === 'wide') return ball.runs_extras === 1 ? 'Wd' : `${ball.runs_extras}Wd`
  if (ball.extra_type === 'noball') {
    const more = ball.runs_batter + ball.runs_extras - 1
    return more ? `Nb+${more}` : 'Nb'
  }
  if (ball.extra_type) return `${ball.runs_extras}${ball.extra_type === 'bye' ? 'B' : 'Lb'}`
  return String(ball.runs_batter)
}

export function deliveryDescription(ball) {
  const runs = ball.runs_batter + ball.runs_extras
  const runText = `${runs} ${runs === 1 ? 'run' : 'runs'}`
  const outcome = ball.is_wicket ? `Wicket, ${ball.wicket_type || 'dismissed'}, ${runText}` :
    ball.extra_type ? `${ball.extra_type}, ${ball.runs_extras} extras, ${ball.runs_batter} batter runs` :
      runText
  return `${ball.bowler} to ${ball.batter}: ${outcome}`
}
