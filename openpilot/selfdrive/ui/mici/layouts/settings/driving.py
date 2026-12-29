from openpilot.cereal import log

from openpilot.system.ui.widgets.scroller import NavScroller
from openpilot.selfdrive.ui.mici.widgets.button import BigParamControl, BigMultiParamToggle
from openpilot.system.ui.lib.application import gui_app
from openpilot.selfdrive.ui.layouts.settings.common import restart_needed_callback
from openpilot.selfdrive.ui.ui_state import ui_state
from openpilot.selfdrive.ui.mici.layouts.settings.initial_cruise_speed import InitialCruiseSpeedButton

PERSONALITY_TO_INT = log.LongitudinalPersonality.schema.enumerants


class DrivingLayoutMici(NavScroller):
  def __init__(self):
    super().__init__()

    self._personality_toggle = BigMultiParamToggle("driving personality", "LongitudinalPersonality", ["aggressive", "standard", "relaxed"],
                                                   description="Standard is recommended.\n" +
                                                               "Aggressive follows closer, with firmer gas and braking.\n" +
                                                               "Relaxed follows at the same distance as Standard, with gentler acceleration.\n" +
                                                               "Use the steering wheel distance button on supported cars.")
    self._initial_cruise_speed = InitialCruiseSpeedButton()
    self._initial_cruise_speed.set_visible(lambda: ui_state.CP is not None and ui_state.has_longitudinal_control and not ui_state.CP.pcmCruise)
    ldw_toggle = BigParamControl("lane departure warnings", "IsLdwEnabled",
                                 description="Warn when you drift across a detected lane line.\n" +
                                             "Only above 31 mph (50 km/h), with no turn signal.")
    # FordSteeringMode param index = option order (selfdrive/car/bluepilot.py STEERING_MODES). Read at car start.
    ford_steering = BigMultiParamToggle("ford steering", "FordSteeringMode", ["angle", "curvature (ford)", "curvature (default)"],
                                        description="Angle and curvature (ford) use BluePilot's Ford steering.\n" +
                                                    "Curvature (default) is comma's stock Ford steering.\n" +
                                                    "Change with the car off; it applies at the next drive.")
    ford_steering.set_visible(lambda: ui_state.CP is not None and ui_state.CP.brand == "ford")
    ford_steering.set_enabled(lambda: ui_state.is_offroad())
    # FordLowSpeedFactor / FordLowSpeedBelow: index = option order (selfdrive/car/bluepilot.py). Read at car start.
    ford_low_speed = BigMultiParamToggle("low-speed steering", "FordLowSpeedFactor", ["standard", "+10%", "+20%", "+30%", "+40%", "+50%"],
                                         description="Angle steering only. Steers harder into tight bends at low speed. " +
                                                     "Try +20-30% if the car runs wide in tight corners; reduce if it feels twitchy.\n" +
                                                     "Change with the car off; it applies at the next drive.")
    ford_low_speed_below = BigMultiParamToggle("low-speed steering below", "FordLowSpeedBelow",
                                               ["20 km/h", "25 km/h", "30 km/h", "35 km/h", "40 km/h", "50 km/h"],
                                               description="The speed the low-speed steering applies below. It fades out over " +
                                                           "the next 10 km/h.\n" +
                                                           "Change with the car off; it applies at the next drive.")
    def ford_angle() -> bool:
      return ui_state.CP is not None and ui_state.CP.brand == "ford" and ui_state.params.get("FordSteeringMode") in (0, None)
    ford_low_speed.set_visible(ford_angle)
    ford_low_speed_below.set_visible(lambda: ford_angle() and ui_state.params.get("FordLowSpeedFactor") not in (0, None))
    for w in (ford_low_speed, ford_low_speed_below):
      w.set_enabled(lambda: ui_state.is_offroad())
    # FordFollowSpeedSigns: read at car start (selfdrive/car/bluepilot.py)
    self._ford_speed_signs = ford_speed_signs = BigParamControl("follow speed signs", "FordFollowSpeedSigns",
                                                                description="Self-drive cruise only. Your maximum speed follows the speed signs, " +
                                                                            "like Ford's intelligent cruise, with the tolerance set in your car's menu. " +
                                                                            "Cruise buttons override until the next sign.\n" +
                                                                            "Change with the car off; it applies at the next drive.")
    ford_speed_signs.set_visible(lambda: ui_state.CP is not None and ui_state.CP.brand == "ford")
    ford_speed_signs.set_enabled(lambda: ui_state.is_offroad())
    # LowSpeedTurns: read when the driving model starts (controls/lib/desire_helper.py)
    low_speed_turns = BigParamControl("low-speed turns", "LowSpeedTurns",
                                      description="Below 20 mph (32 km/h), your turn signal asks EliPilot to turn into a side street " +
                                                  "or at an intersection.\n" +
                                                  "In self-drive, after a stop with the signal on, it waits for you to press the accelerator. " +
                                                  "A chime tells you when to check.\n" +
                                                  "It does not give way for you. Keep your hands on the wheel and be ready to brake.\n" +
                                                  "Change with the car off; it applies at the next drive.")
    low_speed_turns.set_enabled(lambda: ui_state.is_offroad())
    always_on_dm_toggle = BigParamControl("always-on driver monitor", "AlwaysOnDM",
                                          description="Monitor attention even when EliPilot is not engaged. Sleep alerts can still occur with this off.")
    enable_openpilot = BigParamControl("enable EliPilot", "OpenpilotEnabledToggle", toggle_callback=restart_needed_callback,
                                       description="Enable to use EliPilot driver assistance.\n" +
                                                   "Disable to use your car's stock driver assistance.")

    self._scroller.add_widgets([
      self._personality_toggle,
      self._initial_cruise_speed,
      ford_steering,
      ford_low_speed,
      ford_low_speed_below,
      ford_speed_signs,
      low_speed_turns,
      always_on_dm_toggle,
      ldw_toggle,
      enable_openpilot,
    ])

    # Toggle lists
    self._refresh_toggles = (
      ("IsLdwEnabled", ldw_toggle),
      ("LowSpeedTurns", low_speed_turns),
      ("AlwaysOnDM", always_on_dm_toggle),
      ("OpenpilotEnabledToggle", enable_openpilot),
    )

    enable_openpilot.set_enabled(lambda: not ui_state.engaged)
    always_on_dm_toggle.set_enabled(not ui_state.params.get_bool("AlwaysOnDMLock"))

    if ui_state.params.get_bool("ShowDebugInfo"):
      gui_app.set_show_touches(True)
      gui_app.set_show_fps(True)

    ui_state.add_engaged_transition_callback(self._update_toggles)

  def _update_state(self):
    super()._update_state()

    if ui_state.sm.updated["selfdriveState"]:
      personality = PERSONALITY_TO_INT[ui_state.sm["selfdriveState"].personality]
      if personality != ui_state.personality and ui_state.started:
        self._personality_toggle.set_value(self._personality_toggle._options[personality])
      ui_state.personality = personality

  def show_event(self):
    super().show_event()
    self._update_toggles()

  def _update_toggles(self):
    ui_state.update_params()
    self._initial_cruise_speed.refresh()

    if ui_state.CP is not None:
      self._personality_toggle.set_visible(ui_state.has_longitudinal_control)

    # Refresh toggles from params to mirror external changes
    for key, item in self._refresh_toggles:
      item.set_checked(ui_state.params.get_bool(key))

    # Ford: the speed-sign tolerance learned from the car's camera (FordSpeedSignTolerance, saved by selfdrive/car/bluepilot.py)
    self._ford_speed_signs.set_checked(ui_state.params.get_bool("FordFollowSpeedSigns"))
    tolerance = ui_state.params.get("FordSpeedSignTolerance")
    self._ford_speed_signs.set_value(f"tolerance {tolerance:+d} km/h" if tolerance is not None else "tolerance unknown")
