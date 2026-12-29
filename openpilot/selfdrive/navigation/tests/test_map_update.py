"""EliPilot: the map on the device (tiles.LocalTiles), the updater of its files and the map builder (tools/roadmap)."""
import functools
import gzip
import hashlib
import importlib.util
import io
import ipaddress
import json
import re
import tempfile
import threading
import unittest
import zipfile
from contextlib import closing
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch

import requests

from openpilot.selfdrive.navigation import map_update
from openpilot.selfdrive.navigation.pmtiles import PMTiles
from openpilot.selfdrive.navigation.tests.test_navigation import field, make_archive, road_tile
from openpilot.selfdrive.navigation.tiles import LocalTiles, open_tiles


class ReleaseServer(ThreadingHTTPServer):
  files: dict[str, bytes]
  ranges: list[str | None]
  cut: int | None


class ReleaseHandler(BaseHTTPRequestHandler):
  def do_GET(self):
    assert isinstance(self.server, ReleaseServer)
    data = self.server.files.get(self.path.lstrip('/'))
    if data is None:
      self.send_error(404)
      return
    if not self.path.endswith('.json'):
      self.server.ranges.append(self.headers.get('Range'))
    match = re.fullmatch(r'bytes=(\d+)-', self.headers.get('Range', ''))
    self.send_response(206 if match else 200)
    data = data[int(match[1]):] if match else data
    self.send_header('Content-Length', str(len(data)))
    self.end_headers()
    if not self.path.endswith('.json') and self.server.cut is not None:
      data = data[:self.server.cut]  # the connection drops
    self.wfile.write(data)

  def log_message(self, format: str, *args: object) -> None:  # noqa: A002  # stdlib override
    pass


class TestMapUpdate(unittest.TestCase):
  def setUp(self):
    temporary = tempfile.TemporaryDirectory()
    self.addCleanup(temporary.cleanup)
    self.directory = Path(temporary.name) / 'navigation'
    self.server = ReleaseServer(('127.0.0.1', 0), ReleaseHandler)
    self.server.files, self.server.ranges, self.server.cut = {}, [], None
    threading.Thread(target=self.server.serve_forever, kwargs={'poll_interval': 0.01}, daemon=True).start()
    self.addCleanup(self.server.server_close)
    self.addCleanup(self.server.shutdown)
    self.url = f'http://127.0.0.1:{self.server.server_port}/'
    self.enterContext(patch.object(map_update, 'FREE_SPACE_MARGIN', 0))
    self.update = functools.partial(map_update.update_data, self.directory, 'map.pmtiles', map_update.check_map, self.url)
    self.archive = self.publish(make_archive(leaf=True))

  def publish(self, archive, sha256=None):
    info = {'size': len(archive), 'sha256': sha256 or hashlib.sha256(archive).hexdigest(), 'built': '2026-12-29'}
    self.server.files = {'map.json': json.dumps(info).encode(), 'map.pmtiles': archive}
    return archive

  def map(self):
    return (self.directory / 'map.pmtiles').read_bytes()

  def test_install_and_replace(self):
    self.assertTrue(self.update())
    self.assertEqual(self.map(), self.archive)
    self.assertFalse(self.update())  # already up to date
    self.assertEqual(self.server.ranges, [None])
    new = self.publish(make_archive(payload=road_tile('bridge')))
    self.assertTrue(self.update())
    self.assertEqual(self.map(), new)
    self.assertEqual(sorted(p.name for p in self.directory.iterdir()), ['map.json', 'map.pmtiles'])

  def test_resume(self):
    self.enterContext(patch.object(map_update, 'CHUNK', 10))
    self.server.cut = 100
    with self.assertRaises((OSError, requests.RequestException)):
      self.update()
    self.assertFalse((self.directory / 'map.pmtiles').exists())
    self.server.cut = None
    self.assertTrue(self.update())
    self.assertEqual(self.server.ranges, [None, 'bytes=100-'])
    self.assertEqual(self.map(), self.archive)

  def test_bad_map_keeps_the_old_one(self):
    self.update()
    for archive, sha256 in ((self.archive[:-1] + b'x', '0' * 64), (b'not a map' * 50, None)):
      self.publish(archive, sha256)
      with self.assertRaises(ValueError):
        self.update()
      self.assertEqual(self.map(), self.archive)
      self.assertFalse(list(self.directory.glob('*.part')))

  def test_no_mobile_data(self):
    wifi, none, cell = (getattr(map_update.NetworkType, name) for name in ('wifi', 'none', 'cell4G'))
    for network, metered, address, expected in ((wifi, False, '192.168.1.20', True), (wifi, True, '192.168.1.20', False),
                                                (wifi, False, '172.20.10.3', False), (none, False, None, False), (cell, True, '10.0.0.2', False)):
      with self.subTest(network=network, address=address), patch.object(map_update, 'HARDWARE') as hardware, \
           patch.object(map_update, 'local_address', return_value=address and ipaddress.IPv4Address(address)):
        hardware.get_network_type.return_value = network
        hardware.get_network_metered.return_value = metered
        self.assertEqual(map_update.unmetered(), expected)

  def test_no_space(self):
    with patch.object(map_update, 'FREE_SPACE_MARGIN', 1 << 60), self.assertRaisesRegex(OSError, 'free space'):
      self.update()
    self.assertEqual(self.server.ranges, [])

  def test_planner(self):
    data = io.BytesIO()
    with zipfile.ZipFile(data, 'w') as archive:
      for name in ('valhalla/__init__.py', 'valhalla/bin/tool', 'pyvalhalla.libs/a.so'):
        archive.writestr(name, name)
    package = data.getvalue()
    info = {'size': len(package), 'sha256': hashlib.sha256(package).hexdigest()}
    self.server.files['planner.whl'] = package
    self.assertTrue(map_update.update_planner(self.directory, self.url + 'planner.whl', info))
    self.assertFalse(map_update.update_planner(self.directory, self.url + 'planner.whl', info))
    files = sorted(str(p.relative_to(self.directory)) for p in self.directory.rglob('*') if p.is_file())
    self.assertEqual(files, ['planner.json', 'planner/pyvalhalla.libs/a.so', 'planner/valhalla/__init__.py'])

  def test_one_failure_does_not_hold_up_the_rest(self):
    steps = []
    with patch.object(map_update, 'update_data', side_effect=lambda directory, file, check: steps.append(file) or (_ for _ in ()).throw(OSError())), \
         patch.object(map_update, 'update_planner', side_effect=lambda directory: steps.append('planner')):
      self.assertFalse(map_update.update_all(self.directory))
    self.assertEqual(steps, ['map.pmtiles', 'planner', 'routes.tar'])

  def test_local_map_is_used_without_comma(self):
    self.update()
    with patch('openpilot.selfdrive.navigation.tiles.map_dir', return_value=self.directory), \
         patch('openpilot.selfdrive.navigation.tiles.Api') as api, closing(PMTiles(open_tiles())) as archive:
      self.assertIsInstance(archive.source, LocalTiles)
      archive.prefetch([(0, 0, 0)])
      self.assertEqual(archive.get(0, 0, 0), road_tile())
      api.assert_not_called()


@unittest.skipUnless(importlib.util.find_spec('pmtiles'), 'the map builder needs the pmtiles package')
class TestRoadsOnly(unittest.TestCase):
  def test_convert(self):
    from pmtiles.tile import Compression, TileType, zxy_to_tileid
    from pmtiles.writer import Writer

    from openpilot.tools.roadmap.roads_only import convert
    sea = field(3, field(1, b'water') + field(5, 4096))
    tiles = {(14, 9, 9): road_tile(), (15, 100, 100): road_tile(), (15, 101, 100): sea, (15, 100, 101): sea}
    with tempfile.TemporaryDirectory() as directory:
      source, output = Path(directory) / 'in.pmtiles', Path(directory) / 'out.pmtiles'
      with source.open('wb') as f:
        writer = Writer(f)
        for tile_id, data in sorted((zxy_to_tileid(*zxy), data) for zxy, data in tiles.items()):
          writer.write_tile(tile_id, gzip.compress(data))
        header = dict.fromkeys(('min_lon_e7', 'min_lat_e7', 'max_lon_e7', 'max_lat_e7', 'center_lon_e7', 'center_lat_e7', 'center_zoom'), 0)
        writer.finalize(header | {'tile_type': TileType.MVT, 'tile_compression': Compression.GZIP}, {})
      convert(source, output)
      with closing(PMTiles(LocalTiles(output))) as archive:
        self.assertEqual((archive.min_zoom, archive.max_zoom), (15, 15))
        roads = archive.get(15, 100, 100) or b''
        self.assertIn(b'roads', roads)
        self.assertNotIn(b'buildings', roads)
        self.assertEqual(archive.get(15, 101, 100), b'')  # known, without roads
        self.assertIsNone(archive.get(15, 102, 100))  # outside the extract


if __name__ == '__main__':
  unittest.main()
