# auto-data-feed.md — Scheduled JSON feed from a public source

## Goal
Pull data from a public page/API on a schedule, write it to `data/<name>.json`, and serve it
read-only.

## Files

### 1. `fetch.py`
```python
#!/usr/bin/env python3
import json, urllib.request, datetime

URL = "https://api.example.com/data"          # public API or page
OUT = "data/name.json"

def get(url, timeout=30):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    return urllib.request.urlopen(req, timeout=timeout).read().decode("utf-8","replace")

payload = json.loads(get(URL))
payload["updatedAt"] = datetime.datetime.now(datetime.timezone.utc).isoformat()
with open(OUT, "w") as f:
    json.dump(payload, f, indent=1)
```

### 2. `.github/workflows/update.yml`
```yaml
name: data-feed
on:
  schedule:
    - cron: "*/30 * * * *"
  workflow_dispatch:
permissions:
  contents: write
concurrency: data-feed
jobs:
  update:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - run: mkdir -p data && python3 fetch.py
      - run: |
          git config user.name "data-bot"
          git config user.email "data-bot@users.noreply.github.com"
          git add data/name.json
          git diff --cached --quiet || git commit -m "data $(date -u +%H:%M)"
          git push
```

## Gotchas
- **`mkdir -p data` before running** — the script writes to `data/`, which must exist.
- **`permissions: contents: write`** is required for the `git push` step. If push fails with a
  permission error, set Settings > Actions > General > Workflow permissions to "Read and write".
- **Commit only if changed** — `git diff --cached --quiet || git commit ...` skips empty commits.
- **`concurrency`** cancels overlapping runs so two pushes never race.
- **Only commit the data file**, never your source secrets.
- Serve read-only via `https://raw.githubusercontent.com/Arindam5294/<repo>/main/data/name.json`.

## Verify
```bash
curl -s https://raw.githubusercontent.com/Arindam5294/<repo>/main/data/name.json | jq .
```
