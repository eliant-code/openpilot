#!/usr/bin/env python3
"""EliPilot: keeps the OpenStreetMap map, road network and route planner on the device up to date.

Runs with the car off and navigation enabled, on unmetered networks only, never an iPhone hotspot. The map
(map.pmtiles, for drawing) and the road network (routes.tar, for planning) are built by tools/roadmap/ and published as a release of this fork, each
described by a .json file next to it. The planner is Valhalla's published Python package, the version the road network
is built with. An interrupted download resumes, and a new file replaces the old one only once it is complete, matches
its checksum and opens.
"""
import hashlib
import ipaddress
import json
import os
import shutil
import socket
import tarfile
import time
import zipfile
from collections.abc import Callable
from contextlib import closing
from pathlib import Path

import requests

from openpilot.cereal import log
from openpilot.common.hardware import HARDWARE
from openpilot.common.swaglog import cloudlog
from openpilot.selfdrive.navigation.pmtiles import PMTiles
from openpilot.selfdrive.navigation.tiles import LocalTiles, map_dir

MAP_URL = 'https://github.com/eliant-code/openpilot/releases/download/roadmap/'
# Keep the version the same as in .github/workflows/roadmap.yaml
PLANNER_URL = 'https://files.pythonhosted.org/packages/22/24/1d84917eb27c89e077998fddfff2d56c45c558735abfc81fe2f120007913/' + \
              'pyvalhalla-3.9.3-cp312-abi3-manylinux_2_28_aarch64.whl'
PLANNER = {'size': 34904374, 'sha256': 'ae53672819129a7dbe18c097d5413cb35b289503d9d289816431955c652b1cd8'}
NetworkType = log.DeviceState.NetworkType
IPHONE_HOTSPOT = ipaddress.IPv4Network('172.20.10.0/28')
CHECK_PERIOD = 6 * 60 * 60  # seconds
RETRY_PERIOD = 5 * 60
FREE_SPACE_MARGIN = 2 * 1024 ** 3  # bytes to leave free for everything else
CHUNK = 64 * 1024  # bytes; at most this much of an interrupted download is lost


def local_address() -> ipaddress.IPv4Address | None:
  """The device's address on the network it reaches the internet through. Nothing is sent."""
  try:
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
      s.connect(('1.1.1.1', 53))
      return ipaddress.IPv4Address(s.getsockname()[0])
  except OSError:
    return None


def unmetered() -> bool:
  network = HARDWARE.get_network_type()
  if network == NetworkType.none or HARDWARE.get_network_metered(network):
    return False
  # An iPhone's hotspot looks like any Wi-Fi, but it is mobile data
  address = local_address()
  return address is not None and address not in IPHONE_HOTSPOT


def installed(directory: Path, name: str) -> str | None:
  """The checksum of the file on the device, as it was when it was installed."""
  try:
    info = json.loads((directory / f'{name}.json').read_text())
    return info['sha256'] if (directory / info['file']).exists() else None
  except (OSError, ValueError, KeyError, TypeError):
    return None


def download(url: str, part: Path, size: int):
  """Append what is missing of the file to part."""
  have = part.stat().st_size if part.exists() else 0
  if have > size:
    part.unlink()
    have = 0
  if have == size:
    return
  if shutil.disk_usage(part.parent).free < size - have + FREE_SPACE_MARGIN:
    raise OSError('Not enough free space')
  headers = {'Range': f'bytes={have}-', 'Accept-Encoding': 'identity'} if have else {'Accept-Encoding': 'identity'}
  with requests.get(url, headers=headers, stream=True, timeout=30) as response:
    response.raise_for_status()
    resumed = response.status_code == 206
    with part.open('ab' if resumed else 'wb') as f:
      written = have if resumed else 0
      for chunk in response.iter_content(chunk_size=CHUNK):
        written += len(chunk)
        if written > size:
          raise OSError('The download is larger than expected')
        f.write(chunk)
  if written != size:
    raise OSError('The download was cut short')


def checksum(path: Path) -> str:
  with path.open('rb') as f:
    return hashlib.file_digest(f, 'sha256').hexdigest()


def fetch(directory: Path, name: str, url: str, info: dict, check: Callable[[Path], object]) -> Path:
  """Download a file, or the rest of it, and make sure it is the right one."""
  directory.mkdir(parents=True, exist_ok=True, mode=0o700)
  part = directory / f'{name}-{info["sha256"][:16]}.part'
  for old in directory.glob(f'{name}-*.part'):  # an unfinished download of an older version
    if old != part:
      old.unlink()
  download(url, part, int(info['size']))
  try:
    if checksum(part) != info['sha256']:
      raise ValueError(f'{name}: checksum mismatch')
    check(part)
  except Exception:
    part.unlink()  # start over: resuming would keep the damage
    raise
  return part


def finish(directory: Path, name: str, file: str, info: dict):
  (directory / f'{name}.json').write_text(json.dumps(info | {'file': file}))
  cloudlog.event('map_update.installed', name=name)


def check_map(path: Path):
  with closing(PMTiles(LocalTiles(path))):
    pass


def check_routes(path: Path):
  with tarfile.open(path) as archive:
    if archive.next() is None:
      raise ValueError('The road network is empty')


def update_data(directory: Path, file: str, check: Callable[[Path], object], url: str = MAP_URL) -> bool:
  """Install the published file if it is not the one on the device. Returns whether a new one was installed."""
  name = file.split('.', maxsplit=1)[0]
  response = requests.get(f'{url}{name}.json', timeout=30)
  response.raise_for_status()
  info = response.json()
  if installed(directory, name) == info['sha256']:
    return False
  os.replace(fetch(directory, name, url + file, info, check), directory / file)
  finish(directory, name, file, info)
  return True


def update_planner(directory: Path, url: str = PLANNER_URL, info: dict | None = None) -> bool:
  info = PLANNER if info is None else info
  if installed(directory, 'planner') == info['sha256']:
    return False
  package = fetch(directory, 'planner', url, info, zipfile.ZipFile)
  target, new = directory / 'planner', directory / 'planner.new'
  shutil.rmtree(new, ignore_errors=True)
  with zipfile.ZipFile(package) as archive:  # its command line tools are not needed
    archive.extractall(new, [name for name in archive.namelist() if not name.startswith('valhalla/bin/')])
  shutil.rmtree(target, ignore_errors=True)
  os.replace(new, target)
  package.unlink()
  finish(directory, 'planner', 'planner', info)
  return True


def update_all(directory: Path) -> bool:
  """Returns whether everything is up to date; one failure does not hold up the rest."""
  success = True
  for step in (lambda: update_data(directory, 'map.pmtiles', check_map),
               lambda: update_planner(directory),
               lambda: update_data(directory, 'routes.tar', check_routes)):
    try:
      step()
    except Exception:
      cloudlog.exception('map_update.failed')
      success = False
  return success


def main():
  while True:
    done = unmetered() and update_all(map_dir())
    time.sleep(CHECK_PERIOD if done else RETRY_PERIOD)


if __name__ == '__main__':
  main()
