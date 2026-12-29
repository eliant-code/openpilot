"""EliPilot: route planning on the device with Valhalla and OpenStreetMap, without internet, accounts or live traffic.

map_update.py puts both on the device: the planner (planner/) and its road network (routes.tar).
"""
import importlib
import json
import sys

from openpilot.common.swaglog import cloudlog
from openpilot.selfdrive.navigation.tiles import map_dir

CACHE_SIZE = 100 * 1000 * 1000  # bytes


class LocalRoutes:
  def __init__(self, directory):
    planner = str(directory / 'planner')
    if planner not in sys.path:
      sys.path.append(planner)
    valhalla = importlib.import_module('valhalla')
    config = valhalla.get_config(tile_extract=directory / 'routes.tar', tile_dir='')
    config['mjolnir']['max_cache_size'] = CACHE_SIZE
    self.actor = valhalla.Actor(config)

  def plan(self, position, bearing, destination) -> list[dict]:
    """The steps of the fastest route, as Mapbox's Directions API gives them. Positions are (longitude, latitude)."""
    start = {'lon': position[0], 'lat': position[1]}
    if bearing is not None:
      start |= {'heading': round(bearing) % 360, 'heading_tolerance': 90}
    answer = self.actor.route(json.dumps({
      'locations': [start, {'lon': destination[0], 'lat': destination[1]}],
      'costing': 'auto',
      'units': 'kilometers',
      'format': 'osrm',
      'shape_format': 'geojson',
      'banner_instructions': True,
    }))
    return json.loads(answer)['routes'][0]['legs'][0]['steps']


def open_local_routes() -> LocalRoutes | None:
  directory = map_dir()
  if not (directory / 'routes.tar').exists() or not (directory / 'planner').exists():
    return None
  try:
    return LocalRoutes(directory)
  except Exception:
    cloudlog.exception('Unable to open the route planner')
    return None
