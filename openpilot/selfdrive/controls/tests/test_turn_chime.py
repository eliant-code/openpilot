"""EliPilot: the chime while a car with low-speed turns on waits for the accelerator."""
import unittest
from types import SimpleNamespace

from openpilot.selfdrive.controls.lib.turn_chime import TurnChime

DT = .01
NO_LEAD = SimpleNamespace(present=False, dRel=0., vLead=0.)


def car(v=0., left=True, right=False, gas=False):
  return SimpleNamespace(vEgo=v, standstill=v == 0, leftBlinker=left, rightBlinker=right, gasPressed=gas)


def lead(d=5., v=0.):
  return SimpleNamespace(present=True, dRel=d, vLead=v)


class TestTurnChime(unittest.TestCase):
  def setUp(self):
    self.chime = TurnChime(DT)

  def run_for(self, seconds, CS=None, ahead=NO_LEAD, stop=True, active=True):
    out = []
    for i in range(round(seconds / DT)):
      out.append(self.chime.update(CS or car(), active, ahead(i * DT) if callable(ahead) else ahead, stop))
    return [x for x in out if x]

  def test_silent_while_nothing_happens(self):
    self.assertEqual(self.run_for(60), [])
    self.assertEqual(self.run_for(60, ahead=lead()), [])

  def test_car_ahead_moves_off(self):
    self.run_for(3, ahead=lead())
    self.assertEqual(self.run_for(4, ahead=lambda t: lead(5 + t * t, 2 * t)), ['lead'])

  def test_small_or_unclear_movement(self):
    self.run_for(3, ahead=lead())
    self.assertEqual(self.run_for(.8, ahead=lambda t: lead(5 + t, 1.)), [])  # less than a metre
    self.assertEqual(self.run_for(3, ahead=lead(5.8)), [])
    self.assertEqual(self.run_for(3, ahead=lambda t: lead(12 + 3 * t, 3.)), [])  # crossing traffic taken for a car ahead

  def test_model_goes(self):
    self.run_for(3)
    self.assertEqual(self.run_for(.5, stop=False), [])
    self.assertEqual(self.run_for(2, stop=True), [])
    self.assertEqual(self.run_for(10, stop=False), ['model'])

  def test_one_chime_for_both(self):
    self.run_for(3, ahead=lead())
    self.assertEqual(len(self.run_for(4, ahead=lambda t: lead(5 + t * t, 2 * t), stop=False)), 1)

  def test_only_while_waiting(self):
    for kwargs in ({'CS': car(left=False)}, {'CS': car(right=True)}, {'CS': car(gas=True)}, {'CS': car(v=3)}, {'active': False}):
      self.run_for(3, **kwargs)
      self.assertEqual(self.run_for(3, stop=False, **kwargs), [])

  def test_blinker_cancelled_while_waiting(self):
    self.run_for(3)
    self.run_for(1, CS=car(left=False))
    self.assertEqual(self.run_for(3, CS=car(left=False), stop=False), ['model'])


if __name__ == "__main__":
  unittest.main()
