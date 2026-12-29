"""EliPilot: with low-speed turns on, a car that stopped with its blinker on waits for the accelerator. This says when to look."""
from openpilot.selfdrive.controls.lib.desire_helper import waits_for_driver

SETTLE_TIME = 1.  # s, a stop has to be a real one before anything counts as moving off
LEAD_MOVED = 1.  # m further away than while it stood still
LEAD_SPEED = .5  # m/s
LEAD_JUMP = 2.  # m between two updates: another car
LEAD_TIME = .3  # s
MODEL_GO_TIME = .7  # s, the model wants to go for this long without a break
REPEAT_TIME = 5.  # s


class TurnChime:
  def __init__(self, dt):
    self.dt = dt
    self.waiting = False
    self.reset()

  def reset(self):
    self.last_chime = REPEAT_TIME
    self.lead_dist = None
    self.lead_rest = None
    self.lead_rest_time = self.lead_time = 0.
    self.stop_time = self.go_time = 0.
    self.model_stopped = False

  def update(self, CS, active, lead, model_should_stop) -> str | None:
    """Returns 'lead' or 'model' once, when the car ahead moves off or when the model changes from stop to go."""
    self.waiting = active and waits_for_driver(CS, self.waiting)
    if not self.waiting:
      self.reset()
      return None
    self.last_chime += self.dt
    lead_moved = self.update_lead(lead)
    model_goes = self.update_model(model_should_stop)
    if not (lead_moved or model_goes) or self.last_chime < REPEAT_TIME:
      return None
    self.last_chime = 0.
    return 'lead' if lead_moved else 'model'

  def update_lead(self, lead) -> bool:
    if not lead.present or (self.lead_dist is not None and abs(lead.dRel - self.lead_dist) > LEAD_JUMP):
      self.lead_rest = None
      self.lead_rest_time = self.lead_time = 0.
    self.lead_dist = lead.dRel if lead.present else None
    if not lead.present:
      return False
    if abs(lead.vLead) < LEAD_SPEED:
      self.lead_time = 0.
      self.lead_rest_time += self.dt
      if self.lead_rest_time >= SETTLE_TIME and self.lead_rest is None:
        self.lead_rest = lead.dRel
      return False
    self.lead_rest_time = 0.
    if self.lead_rest is None or lead.vLead < LEAD_SPEED or lead.dRel - self.lead_rest < LEAD_MOVED:
      self.lead_time = 0.
      return False
    self.lead_time += self.dt
    if self.lead_time < LEAD_TIME:
      return False
    self.lead_rest = None  # once, until it has stood still again
    return True

  def update_model(self, should_stop) -> bool:
    if should_stop:
      self.go_time = 0.
      self.stop_time += self.dt
      self.model_stopped |= self.stop_time >= SETTLE_TIME
      return False
    self.stop_time = 0.
    self.go_time += self.dt
    if not self.model_stopped or self.go_time < MODEL_GO_TIME:
      return False
    self.model_stopped = False
    return True
