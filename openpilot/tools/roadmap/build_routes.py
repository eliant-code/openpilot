#!/usr/bin/env python3
"""EliPilot: build the road network that Valhalla plans routes on, and describe it for map_update.py.

usage: build_routes.py area.osm.pbf work_directory output_directory [--check]

--check plans a few long Australian drives on the result, so a broken build is not published.
Map data © OpenStreetMap contributors, ODbL.
"""
import json
import subprocess
import sys
from pathlib import Path

import valhalla

from openpilot.tools.roadmap.manifest import describe

# (latitude, longitude) of both ends, and the kilometers the drive may take
CHECKS = (
  ((-33.8688, 151.2093), (-35.2809, 149.1300), (260, 330)),  # Sydney to Canberra
  ((-37.8136, 144.9631), (-34.9285, 138.6007), (680, 800)),  # Melbourne to Adelaide
  ((-42.8821, 147.3272), (-41.4332, 147.1441), (180, 230)),  # Hobart to Launceston
  ((-31.9523, 115.8613), (-33.3271, 115.6414), (150, 200)),  # Perth to Bunbury
)


def build(source: Path, work: Path, output: Path):
  tiles = work / 'tiles'
  tiles.mkdir(parents=True, exist_ok=True)
  config = valhalla.get_config(tile_extract='', tile_dir=tiles, verbose=True)
  # The borders decide which side of the road traffic drives on
  config['mjolnir'] |= {'admin': str(work / 'admins.sqlite'), 'tile_extract': str(output)}
  path = work / 'config.json'
  path.write_text(json.dumps(config))
  for step in (['valhalla_build_admins', '-c', path, source], ['valhalla_build_tiles', '-c', path, source],
               ['valhalla_build_extract', '-c', path, '--overwrite']):
    subprocess.run([str(arg) for arg in step], check=True)


def check(output: Path):
  actor = valhalla.Actor(valhalla.get_config(tile_extract=output, tile_dir=''))
  for start, end, (low, high) in CHECKS:
    locations = [{'lat': lat, 'lon': lon} for lat, lon in (start, end)]
    route = actor.route({'locations': locations, 'costing': 'auto', 'format': 'osrm'})['routes'][0]
    kilometers = route['distance'] / 1000
    print(start, end, round(kilometers), 'km', round(route['duration'] / 60), 'min')
    if not low <= kilometers <= high:
      raise SystemExit('That route has the wrong length')
    if any(step['driving_side'] != 'left' for step in route['legs'][0]['steps']):
      raise SystemExit('Traffic should drive on the left here')


def main():
  source, work, directory = map(Path, sys.argv[1:4])
  directory.mkdir(parents=True, exist_ok=True)
  output = directory / 'routes.tar'
  build(source, work, output)
  if '--check' in sys.argv[4:]:
    check(output)
  describe(output, '© OpenStreetMap contributors (ODbL), via Geofabrik')


if __name__ == '__main__':
  main()
