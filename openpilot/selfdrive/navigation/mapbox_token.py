#!/usr/bin/env python3
"""EliPilot: set the owner's own Mapbox token over SSH, where it can be pasted. The device's screen has a button for it too.

usage: python -m openpilot.selfdrive.navigation.mapbox_token
"""
import getpass
import re

from openpilot.common.params import Params


def token_error(token: str) -> str | None:
  """What is wrong with the token, in words for the owner."""
  if token.startswith('sk.'):
    return "That is a secret token. Use the public one, starting with pk."
  if not re.fullmatch(r'pk\.[\w-]+\.[\w-]+', token, re.ASCII):
    return "That is not a Mapbox token. It starts with pk. and has two dots."
  return None


def main():
  token = getpass.getpass("Paste your public Mapbox token (it stays hidden), then press Enter: ").strip()
  if error := token_error(token):
    raise SystemExit(error)
  Params().put("MapboxToken", token, block=True)
  print("Saved. It is used from the next drive.")


if __name__ == '__main__':
  main()
