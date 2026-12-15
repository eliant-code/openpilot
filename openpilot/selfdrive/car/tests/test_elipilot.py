from itertools import product

from opendbc.bluepilot_lateral.hosts.starpilot.safety_param import bp_safety_param
from opendbc.car import gen_empty_fingerprint
from opendbc.car.ford.interface import CarInterface
from opendbc.car.ford.values import CAR, FordSafetyFlags
from openpilot.common.params import Params
from openpilot.common.test import OpenpilotTestCase
from openpilot.selfdrive.car.bluepilot import BluePilotHost


class TestEliPilot(OpenpilotTestCase):
  def test_focus_cruise_and_steering_modes(self):
    params = Params()
    params.put("FordSpeedSignTolerance", 5, block=True)
    params.put("FordLowSpeedFactor", 2, block=True)
    params.put("FordLowSpeedBelow", 3, block=True)
    for mode, self_drive, signs in product(range(3), (False, True), (False, True)):
      with self.subTest(mode=mode, self_drive=self_drive, signs=signs):
        params.put("FordSteeringMode", mode, block=True)
        params.put_bool("FordFollowSpeedSigns", signs, block=True)
        cp = CarInterface.get_params(CAR.FORD_FOCUS_MK4, gen_empty_fingerprint(), [], alpha_long=self_drive, is_release=False, docs=False)
        ci = CarInterface(cp)
        host = BluePilotHost(ci)

        self.assertEqual(cp.openpilotLongitudinalControl, self_drive)
        self.assertEqual(bool(cp.safetyConfigs[-1].safetyParam & FordSafetyFlags.LONG_CONTROL), self_drive)
        self.assertEqual(ci.CC.iacc_relay, self_drive)
        self.assertEqual(ci.CS.speed_sign_follow, signs)
        self.assertEqual(ci.CS.speed_sign_tolerance_kph, 5)
        self.assertEqual(bool(bp_safety_param(cp)), mode != 2)
        self.assertEqual(host.settings["FordPrefLateralControl"], "1" if mode == 0 else "0")
        self.assertEqual(host.settings["FordLowSpeedFactor_ang"], "1.2")
        self.assertEqual(host.settings["FordLowSpeedBoostBelow_ang"], "35")
