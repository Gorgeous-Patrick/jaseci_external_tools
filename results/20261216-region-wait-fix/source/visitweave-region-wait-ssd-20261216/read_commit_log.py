"""Stopped-owner log aggregation. Whole-process scope includes untimed checks."""
import datetime
import hashlib
import json
import re
import sys
from pathlib import Path
from zoneinfo import ZoneInfo

root = Path(sys.argv[1])
owner = sys.argv[2]
cells = json.loads(sys.argv[3])
assert json.loads((root / 'owner.json').read_text())['owner'] == owner
assert not (root / 'data/postmaster.pid').exists()
path = root / 'startup.log'
stat = path.stat()
assert stat.st_size < 1024**3
bydb = {}
records = {}
for cell in cells:
    bydb.setdefault(cell['database'], []).append(cell)
    records[cell['id']] = dict(commits=0, commit_sum_ms=0.0, commit_max_ms=0.0,
                               over_100ms=0, over_1000ms=0, top=[])
rx = re.compile(rb'duration: ([0-9.]+) ms\s+execute[^:]*: (.*)')
digest = hashlib.sha256()
checkpoints = []
lines = 0
for raw in path.open('rb'):
    digest.update(raw)
    lines += 1
    parts = raw.split(b'|', 4)
    if len(parts) != 5:
        continue
    _, ts, pid, db, body = parts
    if b'checkpoint starting:' in body or b'checkpoint complete:' in body:
        checkpoints.append(dict(timestamp=ts.decode(), message=body.decode(errors='replace').strip()))
    db = db.decode(errors='replace')
    if db not in bydb or b'COMMIT' not in body:
        continue
    match = rx.search(body)
    if not match or match[2].strip().rstrip(b';').upper() != b'COMMIT':
        continue
    timestamp = datetime.datetime.fromisoformat(ts.decode().rsplit(' ', 1)[0]).replace(
        tzinfo=ZoneInfo('America/New_York')).timestamp()
    matched = [c for c in bydb[db] if c['started'] <= timestamp <= c['started'] + c['elapsed_s']]
    assert len(matched) <= 1
    if not matched:
        continue
    r = records[matched[0]['id']]
    ms = float(match[1])
    r['commits'] += 1
    r['commit_sum_ms'] += ms
    r['commit_max_ms'] = max(r['commit_max_ms'], ms)
    r['over_100ms'] += ms > 100
    r['over_1000ms'] += ms > 1000
    r['top'] = sorted(r['top'] + [dict(timestamp=ts.decode(), ms=ms, backend_pid=int(pid))],
                      key=lambda x: x['ms'], reverse=True)[:5]
assert path.stat().st_size == stat.st_size and path.stat().st_mtime_ns == stat.st_mtime_ns
print(json.dumps(dict(passed=True, owner=owner, log_path=str(path), log_bytes=stat.st_size,
                     log_sha256=digest.hexdigest(), lines=lines, cells=records,
                     checkpoints=checkpoints,
                     scope='PostgreSQL execute COMMIT durations in whole process windows, including setup/reset/verify. Not per-workflow attribution, not RTT or client DB wait.')))
