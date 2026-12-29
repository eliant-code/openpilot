from openpilot.cereal import log
from openpilot.common.constants import CV
from openpilot.common.realtime import DT_MDL

LaneChangeState = log.LaneChangeState
LaneChangeDirection = log.LaneChangeDirection

LANE_CHANGE_SPEED_MIN = 20 * CV.MPH_TO_MS
LANE_CHANGE_TIME_MAX = 10.
LANE_CHANGE_START_TIME = 0.5

# EliPilot: the model remembers an instruction for 6.6 s (its desire queue), so a turn is asked for again while the
# blinker is on, for example at a red light, but not once the car is turning. Each time for one frame, and never the same
# turn more often: with the instruction held, this model plans to spin around (140-200 deg instead of 45-70).
TURN_REPEAT_TIME = 5.
TURN_STARTED_ANGLE = 60.  # deg at the steering wheel
# The instruction also makes the model brake later and pull away sooner, so it is not given while the model means to stop
# for a light, a sign or traffic, or while stopped. It is given when the driver starts off again (waits_for_driver).
TURN_SPEED_MIN = 1.  # m/s
TURN_CONFIRM_TIME = 1.  # the time a stop may take to show in the plan
STOP_PLAN_SPEED = 4.  # m/s


def waits_for_driver(carstate, waiting: bool) -> bool:
  """EliPilot: a car that stopped with its blinker on starts with the driver's accelerator only, also if the blinker goes off."""
  stopped = carstate.standstill or carstate.vEgo < TURN_SPEED_MIN / 2
  return stopped and not carstate.gasPressed and (waiting or carstate.leftBlinker != carstate.rightBlinker)


def plans_to_stop(plan_t, plan_v) -> bool:
  """EliPilot: the model's plan slows down as for a stop. Early on that is to 7-13 km/h, in a turn not below 16 km/h."""
  if not len(plan_v):
    return True
  slowest = min(v for t, v in zip(plan_t, plan_v, strict=True) if t >= 2.)
  return slowest < TURN_SPEED_MIN or slowest < min(STOP_PLAN_SPEED, 0.6 * plan_v[0])


class DesireHelper:
  def __init__(self, low_speed_turns: bool = False):
    self.low_speed_turns = low_speed_turns  # EliPilot: LowSpeedTurns
    self.last_turn = log.Desire.none
    self.last_turn_timer = 0.0
    self.turn_confirm_timer = 0.0
    self.blinker_turn = log.Desire.none
    self.turn_started = False
    self.lane_change_state = LaneChangeState.off
    self.lane_change_direction = LaneChangeDirection.none
    self.lane_change_timer = 0.0
    self.prev_one_blinker = False
    self.prev_steering_pressed = False
    self.steering_pressed = False
    self.desire = log.Desire.none

  @staticmethod
  def get_lane_change_direction(CS):
    return LaneChangeDirection.left if CS.leftBlinker else LaneChangeDirection.right

  def update(self, carstate, lateral_active, lane_change_prob, stopping=False):
    v_ego = carstate.vEgo
    one_blinker = carstate.leftBlinker != carstate.rightBlinker
    below_lane_change_speed = v_ego < LANE_CHANGE_SPEED_MIN

    # only count steering presses that start after engaging
    self.steering_pressed = lateral_active and carstate.steeringPressed and (self.steering_pressed or not self.prev_steering_pressed)
    self.prev_steering_pressed = carstate.steeringPressed

    if not lateral_active or self.lane_change_timer > LANE_CHANGE_TIME_MAX:
      self.lane_change_state = LaneChangeState.off
      self.lane_change_direction = LaneChangeDirection.none
      self.lane_change_timer = 0.0
    else:
      if self.lane_change_state == LaneChangeState.off and one_blinker and not self.prev_one_blinker and not below_lane_change_speed:
        self.lane_change_state = LaneChangeState.preLaneChange
        self.lane_change_timer = 0.0
        # Initialize lane change direction to prevent UI alert flicker
        self.lane_change_direction = self.get_lane_change_direction(carstate)

      elif self.lane_change_state == LaneChangeState.preLaneChange:
        # Update lane change direction
        self.lane_change_direction = self.get_lane_change_direction(carstate)

        torque_applied = self.steering_pressed and \
                         ((carstate.steeringTorque > 0 and self.lane_change_direction == LaneChangeDirection.left) or
                          (carstate.steeringTorque < 0 and self.lane_change_direction == LaneChangeDirection.right))

        blindspot_detected = ((carstate.leftBlindspot and self.lane_change_direction == LaneChangeDirection.left) or
                              (carstate.rightBlindspot and self.lane_change_direction == LaneChangeDirection.right))

        if not one_blinker or below_lane_change_speed:
          self.lane_change_state = LaneChangeState.off
          self.lane_change_direction = LaneChangeDirection.none
          self.lane_change_timer = 0.0
        elif torque_applied and not blindspot_detected:
          self.lane_change_state = LaneChangeState.laneChangeStarting
          self.lane_change_timer = 0.0

      elif self.lane_change_state == LaneChangeState.laneChangeStarting:
        self.lane_change_timer += DT_MDL

        if lane_change_prob < 0.02 and self.lane_change_timer >= LANE_CHANGE_START_TIME:
          self.lane_change_timer = 0.0
          if one_blinker:
            self.lane_change_state = LaneChangeState.preLaneChange
            self.lane_change_direction = self.get_lane_change_direction(carstate)
          else:
            self.lane_change_state = LaneChangeState.off
            self.lane_change_direction = LaneChangeDirection.none

    self.prev_one_blinker = one_blinker and lateral_active

    self.desire = log.Desire.none
    if self.lane_change_state == LaneChangeState.laneChangeStarting:
      if self.lane_change_direction == LaneChangeDirection.left:
        self.desire = log.Desire.laneChangeLeft
      elif self.lane_change_direction == LaneChangeDirection.right:
        self.desire = log.Desire.laneChangeRight

    self.update_turn(carstate, lateral_active and one_blinker and below_lane_change_speed, stopping)

  def update_turn(self, carstate, allowed, stopping):
    """EliPilot: one turn for each time the blinker goes on, or for each time the driver starts off with it on."""
    self.last_turn_timer += DT_MDL
    turn = log.Desire.none
    if carstate.leftBlinker != carstate.rightBlinker:
      turn = log.Desire.turnLeft if carstate.leftBlinker else log.Desire.turnRight
    if turn != self.blinker_turn:
      self.blinker_turn = turn
      self.turn_started = False
      self.turn_confirm_timer = 0.0
    # The blinker can still be on when the wheel comes back at the end of the turn: that is not the next turn
    angle = carstate.steeringAngleDeg  # positive is left
    self.turn_started |= angle > TURN_STARTED_ANGLE if turn == log.Desire.turnLeft else angle < -TURN_STARTED_ANGLE

    starts_off = carstate.gasPressed and carstate.vEgo < STOP_PLAN_SPEED  # the driver decided to go, whatever the model thinks
    if not self.low_speed_turns or not allowed or not (starts_off or (carstate.vEgo > TURN_SPEED_MIN and not stopping)):
      self.turn_confirm_timer = 0.0
      return
    self.turn_confirm_timer += DT_MDL
    approaching = self.turn_confirm_timer > TURN_CONFIRM_TIME and not self.turn_started and abs(angle) < TURN_STARTED_ANGLE
    repeat = turn != self.last_turn or self.last_turn_timer > TURN_REPEAT_TIME
    if (starts_off or approaching) and repeat and self.desire == log.Desire.none:
      self.desire = self.last_turn = turn
      self.last_turn_timer = 0.0
