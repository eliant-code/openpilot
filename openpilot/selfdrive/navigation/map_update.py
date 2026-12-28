#!/usr/bin/env python3
"""EliPilot: keeps the OpenStreetMap road map on the device up to date.

Runs with the car off and navigation enabled, on unmetered networks only. The map is built by tools/roadmap/ and
published as a release of this fork: map.json describes the map.pmtiles next to it. An interrupted download resumes,
and a new map replaces the old one only once it is complete, matches its checksum and opens.
"""
import hashlib
import json
import os
import shutil
import time
from contextlib import closing
from pathlib import Path

import requests

from openpilot.common.hardware import HARDWARE
from openpilot.common.swaglog import cloudlog
from openpilot.selfdrive.navigation.pmtiles import PMTiles
from openpilot.selfdrive.navigation.tiles import LocalTiles, map_dir

MAP_URL = 'https://github.com/eliant-code/openpilot/releases/download/roadmap/'
CHECK_PERIOD = 6 * 60 * 60  # seconds
RETRY_PERIOD = 5 * 60
FREE_SPACE_MARGIN = 2 * 1024 ** 3  # bytes to leave free for everything else
CHUNK = 64 * 1024  # bytes; at most this much of an interrupted download is lost


def unmetered() -> bool:
  network = HARDWARE.get_network_type()
  return network != 0 and not HARDWARE.get_network_metered(network)


def installed(directory: Path) -> dict:
  try:
    info = json.loads((directory / 'map.json').read_text())
    return info if (directory / 'map.pmtiles').stat().st_size == info['size'] else {}
  except (OSError, ValueError, KeyError, TypeError):
    return {}


def download(url: str, part: Path, size: int):
  """Append what is missing of the file to part."""
  have = part.stat().st_size if part.exists() else 0
  if have > size:
    part.unlink()
    have = 0
  if have == size:
    return
  if shutil.disk_usage(part.parent).free < size - have + FREE_SPACE_MARGIN:
    raise OSError('Not enough free space for the map')
  headers = {'Range': f'bytes={have}-', 'Accept-Encoding': 'identity'} if have else {'Accept-Encoding': 'identity'}
  with requests.get(url, headers=headers, stream=True, timeout=30) as response:
    response.raise_for_status()
    resumed = response.status_code == 206
    with part.open('ab' if resumed else 'wb') as f:
      written = have if resumed else 0
      for chunk in response.iter_content(chunk_size=CHUNK):
        written += len(chunk)
        if written > size:
          raise OSError('Map download is larger than expected')
        f.write(chunk)
  if written != size:
    raise OSError('Map download was cut short')


def checksum(path: Path) -> str:
  with path.open('rb') as f:
    return hashlib.file_digest(f, 'sha256').hexdigest()


def update(directory: Path, url: str = MAP_URL) -> bool:
  """Install the published map if it is not the one on the device. Returns whether a new one was installed."""
  directory.mkdir(parents=True, exist_ok=True, mode=0o700)
  response = requests.get(url + 'map.json', timeout=30)
  response.raise_for_status()
  info = response.json()
  size, sha256 = int(info['size']), str(info['sha256'])
  if installed(directory).get('sha256') == sha256:
    return False

  part = directory / f'map-{sha256[:16]}.part'
  for old in directory.glob('map-*.part'):  # an unfinished download of an older map
    if old != part:
      old.unlink()
  download(url + 'map.pmtiles', part, size)
  try:
    if checksum(part) != sha256:
      raise ValueError('Map checksum mismatch')
    with closing(PMTiles(LocalTiles(part))):
      pass
  except Exception:
    part.unlink()  # start over: resuming would keep the damage
    raise
  os.replace(part, directory / 'map.pmtiles')
  (directory / 'map.json').write_text(json.dumps(info))
  return True


def main():
  while True:
    period = RETRY_PERIOD
    if unmetered():
      try:
        if update(map_dir()):
          cloudlog.event('map_update.installed')
        period = CHECK_PERIOD
      except Exception:
        cloudlog.exception('map_update.failed')
    time.sleep(period)


if __name__ == '__main__':
  main()
