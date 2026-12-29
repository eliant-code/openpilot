#!/usr/bin/env python3
"""EliPilot: takes a destination from the owner's phone over the local network, without comma prime.

An iPhone shortcut posts JSON to http://comma-<serial>.local:8020/destination with the pairing code and either a link
shared from Apple Maps or Google Maps, or a position:
  {"code": "...", "link": "https://maps.apple.com/..."}
  {"code": "...", "latitude": -33.86, "longitude": 151.21}
  {"code": "...", "clear": true}
It answers {"message": "..."} for the phone to show. The device's firewall blocks this from the mobile network.
"""
import hmac
import json
import math
import re
import secrets
import socket
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs, unquote, urljoin, urlsplit

import requests

from openpilot.common.params import Params
from openpilot.common.swaglog import cloudlog

PORT = 8020
CODE_ALPHABET = 'abcdefghjkmnpqrstuvwxyz23456789'  # without lookalikes
CODE_LENGTH = 8
MAX_BODY = 8192  # bytes
MAX_REDIRECTS = 5
WRONG_CODE_DELAY = 1.0  # seconds; one request at a time, so guessing the code takes far too long

MAP_HOSTS = re.compile(r'(maps\.apple\.com|maps\.apple|maps\.app\.goo\.gl|goo\.gl|(www\.|maps\.)?google\.com(\.au)?)')
NUMBER = r'(-?\d{1,3}(?:\.\d+)?)'
PLACE = re.compile(rf'!3d{NUMBER}!4d{NUMBER}')  # Google: the place itself
VIEW = re.compile(rf'/@{NUMBER},{NUMBER}')  # Google: the middle of the map
PAIR = re.compile(rf'(?:loc:)?\s*{NUMBER}\s*,\s*{NUMBER}\s*')
POSITION_KEYS = ('coordinate', 'daddr', 'destination', 'll', 'query', 'q')


def pairing_code(params: Params) -> str:
  code = params.get('NavPairingCode')
  if not code:
    code = ''.join(secrets.choice(CODE_ALPHABET) for _ in range(CODE_LENGTH))
    params.put('NavPairingCode', code, block=True)
  return code


def address() -> str:
  return f'{socket.gethostname()}.local:{PORT}'


def valid_position(latitude, longitude) -> tuple[float, float] | None:
  latitude, longitude = float(latitude), float(longitude)
  if not (math.isfinite(latitude) and math.isfinite(longitude) and abs(latitude) <= 90 and abs(longitude) <= 180):
    return None
  return (latitude, longitude) if latitude or longitude else None


def link_position(url: str) -> tuple[float, float] | None:
  """The latitude and longitude written in a map link."""
  if match := PLACE.search(unquote(url)):
    return valid_position(*match.groups())
  query = parse_qs(urlsplit(url).query)
  for key in POSITION_KEYS:
    for value in query.get(key, []):
      if match := PAIR.fullmatch(value):
        return valid_position(*match.groups())
  if match := VIEW.search(unquote(url)):
    return valid_position(*match.groups())
  return None


def follow_link(text: str) -> tuple[float, float] | None:
  """The position of a shared link. Short links lead to the full one, on the map services' own sites only."""
  found = re.search(r'https://\S+', text)
  if found is None:
    return None
  url = found[0]
  for _ in range(MAX_REDIRECTS):
    parts = urlsplit(url)
    if parts.scheme != 'https' or not MAP_HOSTS.fullmatch(parts.hostname or ''):
      return None
    if position := link_position(url):
      return position
    with requests.get(url, allow_redirects=False, stream=True, timeout=5) as response:
      location = response.headers.get('Location')
    if not location:
      return None
    url = urljoin(url, location)
  return None


def handle(request, params: Params) -> tuple[int, str]:
  """The HTTP status and the message for the phone."""
  if not isinstance(request, dict):
    return 400, 'That request is not valid.'
  if not hmac.compare_digest(str(request.get('code', '')).strip().lower().encode(), pairing_code(params).encode()):
    time.sleep(WRONG_CODE_DELAY)
    return 403, 'Wrong code. It is in Settings, Developer, "send destinations".'
  if request.get('clear'):
    params.remove('NavDestination')
    return 200, 'Navigation stopped.'
  try:
    if 'latitude' in request or 'longitude' in request:
      position = valid_position(request.get('latitude'), request.get('longitude'))
    else:
      position = follow_link(str(request.get('link', '')))
  except (TypeError, ValueError):
    position = None
  except requests.RequestException:
    return 502, 'The comma could not open that link. Check its internet connection.'
  if position is None:
    return 422, 'No position found in that link. Try sharing the place from Apple Maps.'
  params.put('NavDestination', {'latitude': position[0], 'longitude': position[1]}, block=True)
  return 200, 'Destination sent to EliPilot.'


class DestinationServer(HTTPServer):
  def __init__(self, server_address, params: Params):
    super().__init__(server_address, DestinationHandler)
    self.params = params


class DestinationHandler(BaseHTTPRequestHandler):
  timeout = 5  # seconds; a stalled phone must not block the next one

  def do_POST(self):
    assert isinstance(self.server, DestinationServer)
    try:
      length = int(self.headers.get('Content-Length', 0))
      if self.path != '/destination' or not 0 < length <= MAX_BODY:
        raise ValueError
      request = json.loads(self.rfile.read(length))
    except ValueError:
      request = None
    status, message = handle(request, self.server.params)
    body = json.dumps({'message': message}).encode()
    self.send_response(status)
    self.send_header('Content-Type', 'application/json')
    self.send_header('Content-Length', str(len(body)))
    self.end_headers()
    self.wfile.write(body)

  def log_message(self, format: str, *args: object) -> None:  # noqa: A002  # stdlib override
    pass


def main():
  params = Params()
  pairing_code(params)
  cloudlog.info('destinationd starting')
  DestinationServer(('0.0.0.0', PORT), params).serve_forever()


if __name__ == '__main__':
  main()
