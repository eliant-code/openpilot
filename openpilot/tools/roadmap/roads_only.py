#!/usr/bin/env python3
"""EliPilot: cut a Protomaps extract down to the roads that navigation draws, and describe it for map_update.py.

usage: roads_only.py extract.pmtiles output_directory

Every tile of the extract stays, without its other layers (buildings, water, labels...): to the map renderer a missing
tile means an unknown area, not an empty one. The road data itself is copied unchanged.
Map data © OpenStreetMap contributors, ODbL, from the Protomaps basemap.
"""
import gzip
import hashlib
import json
import mmap
import sys
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path

from pmtiles.reader import MmapSource, Reader, all_tiles
from pmtiles.tile import Compression, TileType, zxy_to_tileid
from pmtiles.writer import Writer

from openpilot.selfdrive.navigation.renderer import ZOOM
from openpilot.selfdrive.navigation.vector_tile import decode_roads, fields

# The renderer picks road widths from these; a schema change that lost them would silently draw every road the same.
REQUIRED_DETAILS = {'motorway', 'trunk', 'primary', 'secondary', 'tertiary', 'residential', 'service'}
CHECK_EVERY = 50  # decode one road tile in this many to count the kinds of road


def varint(value: int) -> bytes:
  output = bytearray()
  while value > 127:
    output.append(value & 127 | 128)
    value >>= 7
  output.append(value)
  return bytes(output)


def keep_roads(tile: bytes) -> bytes:
  """The tile's roads layer, byte for byte, or nothing."""
  for number, wire, layer in fields(tile):
    if number == 3 and wire == 2 and any(n == 1 and w == 2 and v == b'roads' for n, w, v in fields(layer)):
      return varint(number << 3 | wire) + varint(len(layer)) + layer
  return b''


def convert(source: Path, output: Path) -> Counter:
  details: Counter = Counter()
  previous: tuple[bytes, bytes] = (b'', b'')
  road_tiles = 0
  with source.open('rb') as f, output.open('wb') as out:
    header = Reader(MmapSource(f)).header()
    if header['tile_compression'] != Compression.GZIP or header['tile_type'] != TileType.MVT:
      raise ValueError('Expected gzip-compressed vector tiles')
    data = mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ)
    writer = Writer(out)
    for (z, x, y), tile in all_tiles(lambda offset, length: data[offset:offset + length]):
      if z != ZOOM:
        continue
      if tile != previous[0]:  # runs of identical tiles: sea, desert
        roads = keep_roads(gzip.decompress(tile))
        previous = tile, gzip.compress(roads, mtime=0)
        if roads:
          road_tiles += 1
          if road_tiles % CHECK_EVERY == 1:
            details.update(road.detail for road in decode_roads(roads))
      writer.write_tile(zxy_to_tileid(z, x, y), previous[1])
    keys = ('min_lon_e7', 'min_lat_e7', 'max_lon_e7', 'max_lat_e7', 'center_lon_e7', 'center_lat_e7')
    writer.finalize({'tile_type': TileType.MVT, 'tile_compression': Compression.GZIP, 'min_zoom': ZOOM, 'max_zoom': ZOOM,
                     'center_zoom': ZOOM} | {key: header[key] for key in keys},
                    {'attribution': '© OpenStreetMap contributors', 'vector_layers': [{'id': 'roads', 'fields': {}}]})
  return details


def main():
  source, directory = Path(sys.argv[1]), Path(sys.argv[2])
  directory.mkdir(parents=True, exist_ok=True)
  output = directory / 'map.pmtiles'
  details = convert(source, output)
  print(dict(details.most_common()))
  if missing := REQUIRED_DETAILS - details.keys():
    raise SystemExit(f'No {sorted(missing)} roads found: the map format may have changed')
  with output.open('rb') as f:
    sha256 = hashlib.file_digest(f, 'sha256').hexdigest()
  info = {'size': output.stat().st_size, 'sha256': sha256, 'built': datetime.now(UTC).strftime('%Y-%m-%d'),
          'attribution': '© OpenStreetMap contributors (ODbL), via Protomaps'}
  (directory / 'map.json').write_text(json.dumps(info))
  print(info)


if __name__ == '__main__':
  main()
