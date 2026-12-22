import test from 'node:test'
import assert from 'node:assert/strict'
import { deliveryLabel, deliveryDescription } from '../src/overLabels.js'

const ball = (values = {}) => ({
  batter: 'A', bowler: 'B', runs_batter: 0, runs_extras: 0,
  extra_type: null, is_wicket: false, ...values,
})

test('labels legal runs and different extras', () => {
  assert.equal(deliveryLabel(ball({ runs_batter: 4 })), '4')
  assert.equal(deliveryLabel(ball({ extra_type: 'wide', runs_extras: 1 })), 'Wd')
  assert.equal(deliveryLabel(ball({ extra_type: 'wide', runs_extras: 2 })), '2Wd')
  assert.equal(deliveryLabel(ball({ extra_type: 'noball', runs_extras: 1, runs_batter: 4 })), 'Nb+4')
  assert.equal(deliveryLabel(ball({ extra_type: 'bye', runs_extras: 2 })), '2B')
  assert.equal(deliveryLabel(ball({ extra_type: 'legbye', runs_extras: 1 })), '1Lb')
})

test('shows wickets and any runs on the delivery', () => {
  const wicket = ball({ is_wicket: true, wicket_type: 'run-out', runs_batter: 1 })
  assert.equal(deliveryLabel(wicket), 'W+1')
  assert.equal(deliveryDescription(wicket), 'B to A: Wicket, run-out, 1 run')
  assert.equal(deliveryLabel(ball({ is_wicket: true })), 'W')
})
