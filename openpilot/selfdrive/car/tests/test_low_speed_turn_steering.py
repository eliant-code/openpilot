"""EliPilot: a whole indicated turn through the code the car runs (card's BluePilotHost, the Ford car interface and the safety
checks), from the driving model's message to the steering message."""
import numpy as np

from opendbc.can import CANPacker, CANParser
from opendbc.car import Bus, gen_empty_fingerprint, structs
from opendbc.car.ford.interface import CarInterface
from opendbc.car.ford.values import CAR, DBC
from opendbc.car.structs import CarParams
from opendbc.safety.tests.libsafety import libsafety_py
from openpilot.cereal import messaging
from openpilot.common.params import Params
from openpilot.common.test import OpenpilotTestCase
from openpilot.selfdrive.car.bluepilot import BluePilotHost
from openpilot.selfdrive.modeld.constants import ModelConstants

T = np.array(ModelConstants.T_IDXS)
LMC, LKA = 0x3D3, 0x3CA


class Messages(dict):
  seen = {'modelV2': True, 'vehicleParameters': True, 'lateralDelay': True}


def model_message(curvature, v):
  """curvature: a function of the time ahead; positive to the right."""
  msg = messaging.new_message('modelV2')
  m = msg.modelV2
  m.orientationRate.z = [float(curvature(t) * v) for t in T]
  m.orientationRate.t = [float(t) for t in T]
  m.velocity.x = [float(v)] * len(T)
  m.position.x = [float(v * t) for t in T]
  m.position.y = [0.] * len(T)
  lines = m.init('laneLines', 4)
  for i, y in enumerate((-5., -1.7, 1.7, 5.)):
    lines[i].x, lines[i].y = [float(v * t) for t in T], [y] * len(T)
  m.laneLineProbs, m.laneLineStds = [.1] * 4, [1.] * 4
  return msg.modelV2


class TestLowSpeedTurnSteering(OpenpilotTestCase):
  def drive(self, enabled, side, v=4.5, peak=.08, mode=0, blinker=True, turning=0., push=0., pushed=(0., 8.)):
    """8 s: straight, 3 s of turn, straight. Returns (path angle, curvature) sent, positive to that side, and the frames refused."""
    params = Params()
    params.put("FordSteeringMode", mode, block=True)
    params.put_bool("LowSpeedTurns", enabled, block=True)
    CP = CarInterface.get_params(CAR.FORD_FOCUS_MK4, gen_empty_fingerprint(), [], alpha_long=False, is_release=False, docs=False)
    CI = CarInterface(CP)
    host = BluePilotHost(CI)
    dbc = DBC[CAR.FORD_FOCUS_MK4][Bus.pt]
    packer, parser = CANPacker(dbc), CANParser(dbc, [("LateralMotionControl", float("nan"))], 0)
    safety = libsafety_py.libsafety
    safety.set_safety_hooks(CarParams.SafetyModel.ford, CP.safetyConfigs[-1].safetyParam)
    safety.init_tests()
    vehicle, delay = messaging.new_message('vehicleParameters').vehicleParameters, messaging.new_message('lateralDelay').lateralDelay
    vehicle.steerRatio, vehicle.stiffnessFactor, delay.lateralDelay = 15., 1., .2
    plan = lambda t: side * peak * float(np.interp(t, [2., 3., 5., 6.], [0., 1., 1., 0.]))  # noqa: E731

    sent, refused, model = [], 0, None
    for frame in range(800):
      now = frame * .01
      safety.set_timer(frame * 10000)
      if frame % 5 == 0:
        # as the driving model's plan does, it starts from how the car turns now
        model = model_message(lambda ahead, now=now: plan(now + ahead) * float(np.interp(ahead, [0., .8], [turning, 1.])), v)
      host.update(Messages(modelV2=model, vehicleParameters=vehicle, lateralDelay=delay))
      signal = (1 if side < 0 else 2) if blinker else 0
      # turning: how much of the plan the car turns now (0: the wheel stands still, less than asked all the way)
      can = [packer.make_can_msg("BrakeSysFeatures", 0, {"Veh_V_ActlBrk": v * 3.6, "VehVActlBrk_D_Qf": 3}),
             packer.make_can_msg("EngVehicleSpThrottle2", 0, {"Veh_V_ActlEng": v * 3.6, "VehVActlEng_D_Qf": 3}),
             packer.make_can_msg("Yaw_Data_FD1", 0, {"VehYaw_W_Actl": -plan(now) * v * turning, "VehYawWActl_D_Qf": 3}),
             packer.make_can_msg("SteeringPinion_Data", 0, {"StePinComp_An_Est": -plan(now) * 2330 * turning, "StePinCompAnEst_D_Qf": 3}),
             packer.make_can_msg("EPAS_INFO", 0, {"SteeringColumnTorque": -side * push if abs(plan(now)) > .001 and pushed[0] <= now < pushed[1] else 0.}),
             packer.make_can_msg("EngBrakeData", 0, {"CcStat_D_Actl": 5}),
             packer.make_can_msg("Steering_Data_FD1", 0, {"TurnLghtSwtch_D_Stat": signal})]
      for addr, dat, bus in can:
        safety.safety_rx_hook(libsafety_py.make_CANPacket(addr, bus, dat))
      safety.set_controls_allowed(True)
      CI.update([(int(now * 1e9) + 1, can)])
      CC = structs.CarControl(enabled=True, latActive=True)
      CC.actuators.curvature = plan(now + .2)
      _, sends = CI.apply(CC.as_reader(), int(now * 1e9) + 1)
      for addr, dat, bus in sends:
        if addr in (LMC, LKA):
          accepted = safety.safety_tx_hook(libsafety_py.make_CANPacket(addr, bus, dat))
          refused += not accepted
          if addr == LMC:
            parser.update([(int(now * 1e9) + 1, [(addr, dat, 0)])])
            d = parser.vl["LateralMotionControl"]
            sent.append((-side * d["LatCtlPath_An_Actl"], -side * d["LatCtlCurv_No_Actl"]))
    return np.array(sent), refused

  def test_both_signals_in_an_indicated_turn(self):
    for side in (-1, 1):
      for v in (2.5, 4.5, 6.5, 8.):
        with self.subTest(side=side, v=v):
          sent, refused = self.drive(True, side, v)
          self.assertEqual(refused, 0)
          self.assertGreater(sent[:, 0].max(), .49)
          self.assertGreater(sent[:, 1].max(), .019)
          self.assertGreater(sent.min(), -.05)  # never much to the other side
          np.testing.assert_allclose(sent[-10:], 0., atol=.002)  # and lets go at the end

  def test_keeps_steering_while_the_driver_helps(self):
    # push: Nm into the turn. The wheel is beyond 45 deg for over 3 s, which counts as the driver taking over otherwise
    for side in (-1, 1):
      for v in (2.5, 4.5, 8.):
        with self.subTest(side=side, v=v):
          turn = {'side': side, 'v': v, 'turning': .7, 'peak': .06}
          sent, refused = self.drive(True, push=2.5, **turn)
          self.assertEqual(refused, 0)
          alone, _ = self.drive(True, **turn)
          self.assertGreaterEqual((sent - alone).min(), -1e-3)  # never less than without the help
          self.assertGreater(sent[50:84].sum(axis=1).min(), .1)
          self.assertGreater(sent[80:100, 1].min(), .01)
          for other in ({'push': -2.5}, {'push': 2.5, 'blinker': False}):  # against the turn, and without the blinker
            sent, refused = self.drive(True, **(turn | other))
            self.assertEqual(refused, 0)
            np.testing.assert_allclose(sent[85:100], 0., atol=1e-3)
          sent, refused = self.drive(False, push=2.5, **turn)  # option off: as it was
          self.assertEqual(refused, 0)
          np.testing.assert_allclose(sent[85:100], 0., atol=1e-3)

  def test_no_pause_after_a_nudge(self):
    for side in (-1, 1):
      for v, peak in ((11., .006), (18., .003), (27., .0015)):
        for push in (-2., 2.):
          with self.subTest(side=side, v=v, push=push):
            bend = {'side': side, 'v': v, 'peak': peak, 'blinker': False, 'turning': 1.}
            sent, refused = self.drive(True, push=push, pushed=(3., 4.), **bend)
            alone, _ = self.drive(True, **bend)
            self.assertEqual(refused, 0)
            self.assertGreater(alone[60:95, 0].min(), .01)
            np.testing.assert_allclose(sent[60:95], alone[60:95], atol=2e-3)  # 3 to 4.75 s: as if the wheel wasn't touched

  def test_curvature_only_when_it_is_on_and_indicated(self):
    for kwargs in ({'enabled': False}, {'enabled': True, 'blinker': False}, {'enabled': True, 'v': 9.2}, {'enabled': True, 'peak': .004}):
      with self.subTest(**kwargs):
        sent, refused = self.drive(side=1, **kwargs)
        self.assertEqual(refused, 0)
        self.assertGreater(sent[:, 0].max(), .01)
        np.testing.assert_allclose(sent[:, 1], 0., atol=1e-6)
        plain, _ = self.drive(side=1, **(kwargs | {'enabled': False}))
        np.testing.assert_array_equal(sent, plain)
