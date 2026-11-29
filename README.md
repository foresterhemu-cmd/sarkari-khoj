# Sarkari Khoj: self-hosted package

A government-jobs search site that updates itself. A scheduled script collects new notifications from feeds you choose, saves them to `public/jobs.json`, and redeploys the site, so new jobs appear within about 15 minutes with nobody involved.

## What is inside
- `public/index.html` is the website. It reads `jobs.json` each time it opens and hides expired posts.
- `public/jobs.json` holds the jobs. It starts with 39 real notifications from 29 Nov 2026.
- `scripts/fetch_jobs.py` reads the feeds in `sources.json` and merges new jobs into `jobs.json`.
- `sources.json` lists the feeds. **Both examples are switched off.** Open the feed's site, read its terms, then set `"enabled": true`. Add any RSS or Atom feed, ideally an official one.
- `.github/workflows/update.yml` runs the script every 15 minutes and redeploys to GitHub Pages.

## Put it online (free, about 10 minutes)
1. Create a GitHub account, then a new public repository, for example `sarkari-khoj`.
2. Upload everything in this folder, including the hidden `.github` folder, to the repository's `main` branch.
3. Go to Settings, then Pages, and set Source to **GitHub Actions**.
4. In `sources.json`, set `"enabled": true` for the feeds you want.
5. Open the Actions tab, choose "Update jobs and deploy", and click Run workflow. Your site address appears when it finishes.
6. For your own domain such as sarkarikhoj.in, buy it from a registrar and add it under Settings, then Pages, then Custom domain.

## Test on your computer
```
python scripts/fetch_jobs.py
cd public && python -m http.server 8000
```
Then open http://localhost:8000. Opening index.html by double-click will not work because browsers block loading jobs.json from a file.

## Things to know
- A job is added only when a last date can be read from the feed item. Others are skipped and counted in the log.
- Organisation, post, category, state and qualification are read from the title and text by simple rules, so some will be wrong. Check new entries now and then, or use feeds that publish clean titles.
- GitHub may run scheduled jobs a few minutes late, and it pauses them after 60 days with no repository activity. If that happens, click Run workflow again.
- Respect each feed's terms. Do not copy full notification text. The site links to the source.
- Netlify, Vercel or your own server also work for the site, but they need their own scheduler to run `fetch_jobs.py`.
