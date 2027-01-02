# Granular News

Collects the sources in `feeds.yaml` every morning, scheduled hourly from 01:43 to 06:43 Japan time because GitHub often starts late, has Claude summarize
and group them, and publishes a phone page with GitHub Pages. Items appear once, newest first, up to
the cap of each source. AI never picks or drops items.

**Set up**
1. Settings > Secrets and variables > Actions: add `YOUTUBE_API_KEY` (free, from Google Cloud with
   "YouTube Data API v3" enabled) and `ANTHROPIC_API_KEY` (paid by use). Both are optional: without
   the first it uses YouTube's public feeds, which often fail; without the second it shows feed text.
2. Settings > Pages > Source: GitHub Actions.
3. Actions > Build morning feed > Run workflow.

**Change sources** by editing `feeds.yaml`, then run `python -m feeder --check` to test every feed.

    pip install -r requirements.txt
    python -m feeder && python -m http.server -d site
    python -m unittest discover tests
