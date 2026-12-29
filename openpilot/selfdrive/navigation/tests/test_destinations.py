"""EliPilot: destinations from the phone (destinationd) and routes planned on the device (local_routes)."""
import json
import tempfile
import threading
import unittest
from http.client import HTTPConnection
from pathlib import Path
from unittest.mock import MagicMock, patch

import requests

from openpilot.selfdrive.navigation import destinationd
from openpilot.selfdrive.navigation.destinationd import DestinationServer, follow_link, handle, link_position, pairing_code
from openpilot.selfdrive.navigation.local_routes import LocalRoutes, open_local_routes
from openpilot.selfdrive.navigation.tests.test_navigation import mapbox_response, route_engine


def fake_params(values):
  params = MagicMock()
  params.get.side_effect = values.get
  params.put.side_effect = lambda key, value, block=False: values.__setitem__(key, value)
  params.remove.side_effect = lambda key: values.pop(key, None)
  return params


class TestLinks(unittest.TestCase):
  def test_positions(self):
    for url, position in (
      ('https://maps.apple.com/place?address=Sydney&coordinate=-33.856784,151.215297&name=Opera%20House', (-33.856784, 151.215297)),
      ('https://maps.apple.com/?ll=-33.85,151.21&q=Opera%20House', (-33.85, 151.21)),
      ('https://www.google.com/maps/place/Opera/@-33.80,151.20,17z/data=!3m1!4b1!4m6!3d-33.8567844!4d151.2152967', (-33.8567844, 151.2152967)),
      ('https://www.google.com/maps/@-33.80,151.20,17z', (-33.8, 151.2)),
      ('https://maps.google.com/?q=-33.8567844%2C151.2152967', (-33.8567844, 151.2152967)),
      ('https://www.google.com/maps/search/?api=1&query=-33.8,+151.2', (-33.8, 151.2)),
      ('https://maps.google.com/?q=Sydney+Opera+House', None),
      ('https://maps.apple.com/?ll=-133.85,151.21', None),
      ('https://maps.apple.com/?ll=0,0', None),
    ):
      with self.subTest(url):
        self.assertEqual(link_position(url), position)

  def test_short_links_stay_on_map_sites(self):
    def answer(location):
      response = MagicMock(headers={'Location': location} if location else {})
      response.__enter__.return_value = response
      return response
    with patch('requests.get', return_value=answer('https://maps.apple.com/place?coordinate=-33.8,151.2')) as get:
      self.assertEqual(follow_link('Opera House\nhttps://maps.apple/p/abc'), (-33.8, 151.2))
      get.assert_called_once()
    for location in ('http://192.168.0.1/', 'https://maps.apple.com.evil.example/?ll=-33.8,151.2', None):
      with patch('requests.get', return_value=answer(location)) as get:
        self.assertIsNone(follow_link('https://maps.app.goo.gl/abc'))
        get.assert_called_once()
    with patch('requests.get', return_value=answer('https://maps.app.goo.gl/abc')) as get:  # in circles
      self.assertIsNone(follow_link('https://maps.app.goo.gl/abc'))
      self.assertEqual(get.call_count, destinationd.MAX_REDIRECTS)
    with patch('requests.get') as get:
      for text in ('', 'no link', 'https://evil.example/?ll=-33.8,151.2', 'http://maps.apple.com/?ll=-33.8,151.2'):
        self.assertIsNone(follow_link(text))
      get.assert_not_called()


class TestDestinations(unittest.TestCase):
  def setUp(self):
    self.values: dict = {}
    self.params = fake_params(self.values)
    self.code = pairing_code(self.params)
    self.enterContext(patch.object(destinationd, 'WRONG_CODE_DELAY', 0))

  def test_code(self):
    self.assertEqual(len(self.code), destinationd.CODE_LENGTH)
    self.assertEqual(pairing_code(self.params), self.code)  # it stays
    for code in ('', 'wrong', None, self.code[:-1], 'é'):
      self.assertEqual(handle({'code': code, 'latitude': -33.8, 'longitude': 151.2}, self.params)[0], 403)
    self.assertNotIn('NavDestination', self.values)

  def test_requests(self):
    self.assertEqual(handle({'code': f' {self.code.upper()} ', 'latitude': '-33.8', 'longitude': 151.2}, self.params)[0], 200)
    self.assertEqual(self.values['NavDestination'], {'latitude': -33.8, 'longitude': 151.2})
    for bad in ({}, {'latitude': 91, 'longitude': 0}, {'latitude': 'nan', 'longitude': 1}, {'latitude': 1}, {'link': 'nothing'}, {'link': None}):
      self.assertEqual(handle({'code': self.code} | bad, self.params)[0], 422)
    self.assertEqual(self.values['NavDestination'], {'latitude': -33.8, 'longitude': 151.2})  # kept
    with patch('requests.get', side_effect=requests.ConnectionError):
      self.assertEqual(handle({'code': self.code, 'link': 'https://maps.apple/p/abc'}, self.params)[0], 502)
    self.assertEqual(handle({'code': self.code, 'clear': True}, self.params)[0], 200)
    self.assertNotIn('NavDestination', self.values)

  def test_server(self):
    server = DestinationServer(('127.0.0.1', 0), self.params)
    threading.Thread(target=server.serve_forever, kwargs={'poll_interval': 0.01}, daemon=True).start()
    self.addCleanup(server.server_close)
    self.addCleanup(server.shutdown)

    def post(body, path='/destination'):
      connection = HTTPConnection('127.0.0.1', server.server_port, timeout=5)
      connection.request('POST', path, body)
      response = connection.getresponse()
      message = json.loads(response.read())['message']
      connection.close()
      return response.status, message
    good = json.dumps({'code': self.code, 'link': 'https://maps.apple.com/?ll=-33.8,151.2'})
    for body, path in ((b'', '/destination'), (b'{', '/destination'), (b'[1]', '/destination'), (b'x' * 9000, '/destination'), (good, '/other')):
      self.assertEqual(post(body, path)[0], 400)
    self.assertEqual(post(good), (200, 'Destination sent to EliPilot.'))
    self.assertEqual(self.values['NavDestination'], {'latitude': -33.8, 'longitude': 151.2})


class TestLocalRoutes(unittest.TestCase):
  STEPS = [{'geometry': {'coordinates': [[0, 0], [0.001, 0]]}, 'distance': 111, 'duration': 10, 'bannerInstructions': []}]

  def test_request(self):
    routes = LocalRoutes.__new__(LocalRoutes)
    routes.actor = MagicMock()
    routes.actor.route.return_value = json.dumps(mapbox_response(self.STEPS).json())
    self.assertEqual(routes.plan((151.2, -33.8), 359.7, (151.3, -33.9)), self.STEPS)
    request = json.loads(routes.actor.route.call_args.args[0])
    self.assertEqual(request['locations'], [{'lon': 151.2, 'lat': -33.8, 'heading': 0, 'heading_tolerance': 90}, {'lon': 151.3, 'lat': -33.9}])
    routes.plan((151.2, -33.8), None, (151.3, -33.9))
    self.assertNotIn('heading', routes.actor.route.call_args.args[0])

  def test_navd_plans_on_the_device(self):
    local = MagicMock()
    local.plan.return_value = self.STEPS
    with patch('openpilot.selfdrive.navigation.navd.open_local_routes', return_value=local), patch('requests.get') as get:
      engine = route_engine(MagicMock(), MagicMock(), {})
      engine.last_position, engine.last_bearing = (0, 0), 90
      engine.calculate_route((0.001, 0))
      self.assertEqual((engine.step_idx, engine.route), (0, self.STEPS))
      local.plan.assert_called_once_with((0, 0), 90, (0.001, 0))
      local.plan.side_effect = RuntimeError('No suitable edges near location')
      engine.calculate_route((0.001, 0))
      self.assertIsNone(engine.route)
      get.assert_not_called()

  def test_falls_back_without_files(self):
    with tempfile.TemporaryDirectory() as directory, \
         patch('openpilot.selfdrive.navigation.local_routes.map_dir', return_value=Path(directory)):
      self.assertIsNone(open_local_routes())
      (Path(directory) / 'planner').mkdir()
      (Path(directory) / 'routes.tar').write_bytes(b'damaged')
      with patch('openpilot.selfdrive.navigation.local_routes.LocalRoutes', side_effect=OSError):
        self.assertIsNone(open_local_routes())


if __name__ == '__main__':
  unittest.main()
