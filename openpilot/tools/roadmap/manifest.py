"""EliPilot: the description next to a published file, which map_update.py goes by."""
import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path

RELEASE_FILE_LIMIT = 2 * 1024 ** 3  # bytes, GitHub's


def describe(path: Path, attribution: str):
  size = path.stat().st_size
  if size >= RELEASE_FILE_LIMIT:
    raise SystemExit(f'{path.name} is too large for a GitHub release: {size} bytes')
  with path.open('rb') as f:
    sha256 = hashlib.file_digest(f, 'sha256').hexdigest()
  info = {'size': size, 'sha256': sha256, 'built': datetime.now(UTC).strftime('%Y-%m-%d'), 'attribution': attribution}
  path.with_suffix('.json').write_text(json.dumps(info))
  print(info)
