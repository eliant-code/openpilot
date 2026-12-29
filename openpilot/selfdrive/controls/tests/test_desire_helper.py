"""EliPilot: low-speed turns, where the blinker asks the model to turn (LowSpeedTurns)."""
import unittest
from types import SimpleNamespace

import numpy as np

from openpilot.cereal import log
from openpilot.common.realtime import DT_MDL
from openpilot.selfdrive.controls.lib.accel_boost import AccelBoost
from openpilot.selfdrive.controls.lib.desire_helper import (LANE_CHANGE_SPEED_MIN, TURN_CONFIRM_TIME, TURN_REPEAT_TIME, DesireHelper,
                                                            plans_to_stop, waits_for_driver)

Desire = log.Desire
SLOW, FAST = LANE_CHANGE_SPEED_MIN - 1, LANE_CHANGE_SPEED_MIN + 1
MODEL_MEMORY = 6.6  # s


def car(v=SLOW, left=False, right=False, pressed=False, torque=0., angle=0., gas=False):
  return SimpleNamespace(vEgo=v, standstill=v == 0, gasPressed=gas, leftBlinker=left, rightBlinker=right, steeringPressed=pressed, steeringTorque=torque,
                         leftBlindspot=False, rightBlindspot=False, steeringAngleDeg=angle)


def run(helper, state, seconds, active=True, lane_change_prob=1.):
  desires = []
  for _ in range(round(seconds / DT_MDL)):
    helper.update(state, active, lane_change_prob)
    desires.append(helper.desire)
  return desires


def pulses(desires, desire):
  """The frames modeld passes the instruction on at: only where it starts (ModelState.run)."""
  on = np.array([d == desire for d in [Desire.none, *desires]])
  return np.flatnonzero(on[1:] & ~on[:-1])


class TestLowSpeedTurns(unittest.TestCase):
  def setUp(self):
    self.helper = DesireHelper(low_speed_turns=True)

  def test_off_by_default(self):
    for state in (car(left=True), car(right=True), car(v=2, left=True)):
      self.assertEqual(set(run(DesireHelper(), state, 20)), {Desire.none})

  def test_direction(self):
    for state, turn in ((car(left=True), Desire.turnLeft), (car(right=True), Desire.turnRight)):
      desires = run(self.helper, state, 4)
      self.assertEqual(desires.count(turn), 1)
      self.assertEqual(desires.count(Desire.none), len(desires) - 1)
      self.assertAlmostEqual(pulses(desires, turn)[0] * DT_MDL, TURN_CONFIRM_TIME, delta=.1)
      run(self.helper, car(), 1)
    self.assertEqual(set(run(self.helper, car(), 1)), {Desire.none})
    self.assertEqual(set(run(self.helper, car(left=True, right=True), 1)), {Desire.none})  # hazard lights

  def test_only_slow_and_engaged(self):
    self.assertEqual(set(run(self.helper, car(v=FAST, left=True), 5)), {Desire.none})
    self.assertIn(Desire.turnLeft, run(self.helper, car(left=True), 2))  # slowed down for the turn
    self.assertEqual(set(run(self.helper, car(left=True), 5, active=False)), {Desire.none})

  def test_model_does_not_forget_on_a_long_approach(self):
    starts = pulses(run(self.helper, car(right=True), 60), Desire.turnRight) * DT_MDL
    self.assertLess(starts[0], TURN_CONFIRM_TIME + 0.1)
    self.assertLess(np.diff(starts).max(), MODEL_MEMORY)
    self.assertLess(60 - starts[-1], MODEL_MEMORY)

  def test_not_asked_at_a_stop(self):
    def approach(stopping, v):
      self.helper.update(car(v=v, right=True), True, 0., stopping)
      return self.helper.desire
    self.assertEqual({approach(True, v) for v in np.linspace(SLOW, 0, 100)}, {Desire.none})  # the model stops at the light
    self.assertEqual({approach(False, 0.) for _ in range(1000)}, {Desire.none})  # it turns green
    self.assertEqual([approach(False, v) for v in np.linspace(0, 5, 80)].count(Desire.turnRight), 1)  # the driver starts off

  def test_asked_at_once_when_the_driver_starts_off(self):
    run(self.helper, car(v=0, left=True), 10)
    self.helper.update(car(v=0, left=True, gas=True), True, 0., True)  # the model would rather wait
    self.assertEqual(self.helper.desire, Desire.turnLeft)
    self.assertEqual(set(run(self.helper, car(v=2, left=True, gas=True), 4)), {Desire.none})

  def test_plans_to_stop(self):
    t = [10 * (i / 32) ** 2 for i in range(33)]
    self.assertTrue(plans_to_stop(t, [max(8 - 2 * x, 0) for x in t]))
    self.assertTrue(plans_to_stop(t, [0] * 33))
    self.assertTrue(plans_to_stop(t, [max(8 - 2 * x, 3) for x in t]))  # a stop, seen early
    self.assertFalse(plans_to_stop(t, [max(10 - 2 * x, 4.5) for x in t]))  # slows for the turn
    self.assertFalse(plans_to_stop(t, [2.] * 33))  # creeps along
    self.assertFalse(plans_to_stop(t, [min(x, 5) for x in t]))  # starts off
    self.assertTrue(plans_to_stop([], []))

  def test_waits_for_the_driver_after_a_stop(self):
    self.assertTrue(waits_for_driver(car(v=0, left=True), False))
    self.assertTrue(waits_for_driver(car(v=.3, right=True), False))
    self.assertTrue(waits_for_driver(car(v=0), True))  # the blinker is cancelled
    for state in (car(v=0), car(v=0, left=True, right=True), car(v=0, left=True, gas=True), car(v=2, left=True)):
      self.assertFalse(waits_for_driver(state, False))
    for state in (car(v=0, gas=True), car(v=2)):
      self.assertFalse(waits_for_driver(state, True))

  def test_not_asked_again_in_the_same_turn(self):
    for state, turn, sign in (('right', Desire.turnRight, -1), ('left', Desire.turnLeft, 1)):
      self.assertIn(turn, run(self.helper, car(**{state: True}), 2))
      for angle in (100, 300, 200, 50, 0):  # through the turn and out of it, with the blinker still on
        self.assertEqual(set(run(self.helper, car(angle=sign * angle, **{state: True}), 3)), {Desire.none})
      run(self.helper, car(), 6)
      self.assertIn(turn, run(self.helper, car(**{state: True}), 2))  # the next turn
      run(self.helper, car(), 6)

  def test_not_asked_when_engaged_halfway_a_turn(self):
    run(self.helper, car(left=True, angle=100), 2, active=False)
    for angle in (100, 30):
      self.assertEqual(set(run(self.helper, car(left=True, angle=angle), 8)), {Desire.none})

  def test_asked_again_after_waiting_halfway_a_turn(self):
    run(self.helper, car(right=True, angle=-150), 2)
    run(self.helper, car(v=0, right=True, angle=-150), 8)
    self.assertIn(Desire.turnRight, run(self.helper, car(v=1, right=True, angle=-150, gas=True), 1))

  def test_change_of_direction(self):
    self.assertIn(Desire.turnLeft, run(self.helper, car(left=True), 2))
    desires = run(self.helper, car(right=True), 3)
    self.assertNotIn(Desire.turnLeft, desires)
    self.assertAlmostEqual(pulses(desires, Desire.turnRight)[0] * DT_MDL, TURN_CONFIRM_TIME, delta=.1)
    self.assertEqual(set(run(DesireHelper(low_speed_turns=True), car(left=True), .9)), {Desire.none})  # flicked the wrong way

  def test_never_asked_in_quick_succession(self):
    """Around 32 km/h, or with EliPilot or the blinker going on and off: instructions that add up make the model spin around."""
    rng = np.random.default_rng(1)
    desires = []
    for _ in range(400):
      desires += run(self.helper, car(v=float(rng.choice([SLOW, FAST])), right=bool(rng.random() < .9)), 1., active=bool(rng.random() < .9))
    starts = pulses(desires, Desire.turnRight) * DT_MDL
    self.assertEqual(desires.count(Desire.turnRight), len(starts))  # one frame each
    self.assertGreater(len(starts), 5)
    self.assertGreater(np.diff(starts).min(), TURN_REPEAT_TIME)

  def test_lane_changes_are_the_same(self):
    """Any drive gives the same lane changes with the option on, and only turns are added below 32 km/h."""
    rng = np.random.default_rng(0)
    for _ in range(200):
      off, on = DesireHelper(), DesireHelper(low_speed_turns=True)
      for _ in range(40):
        left, right = rng.random(2) < .4
        torque = float(rng.choice([-1, 0, 1]))
        state = car(float(rng.uniform(0, 2 * LANE_CHANGE_SPEED_MIN)), bool(left), bool(right), bool(torque), torque)
        active, prob = bool(rng.random() < .85), float(rng.choice([0., 1.]))
        for _ in range(int(rng.integers(1, 40))):
          off.update(state, active, prob)
          on.update(state, active, prob)
          self.assertEqual((off.lane_change_state, off.lane_change_direction), (on.lane_change_state, on.lane_change_direction))
          if off.desire != on.desire:
            self.assertEqual(off.desire, Desire.none)
            self.assertIn(on.desire, (Desire.turnLeft, Desire.turnRight))
            self.assertTrue(active and state.vEgo < LANE_CHANGE_SPEED_MIN and left != right)

  def test_no_extra_acceleration_in_a_turn(self):
    def boost(option, curvature=0., **kwargs):
      model = SimpleNamespace(position=SimpleNamespace(x=[0., 100.], t=[0., 10.]), action=SimpleNamespace(desiredCurvature=curvature))
      sm = {'selfdriveState': SimpleNamespace(personality=log.LongitudinalPersonality.aggressive), 'carState': car(**kwargs), 'modelV2': model}
      accel_boost = AccelBoost(low_speed_turns=option)
      for _ in range(200):
        accel = accel_boost.update(sm, 1., 0.)
      return accel - 1.
    self.assertAlmostEqual(boost(False, v=5, left=True), .5, places=2)  # as before with the option off
    self.assertAlmostEqual(boost(True, v=5), .5, places=2)
    for state in ({'v': 5, 'left': True}, {'v': 5, 'curvature': -.05}):
      self.assertAlmostEqual(boost(True, **state), 0.)


if __name__ == '__main__':
  unittest.main()
