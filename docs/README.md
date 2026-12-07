# Mindchan docs site

Static documentation for GitHub Pages. No build step, no dependencies.

- `index.html` — landing page
- `sdk.html` — Mindchan SDK guide with examples
- `frontend.html` — dashboard/frontend guide with examples
- `assets/` — stylesheet, small enhancement script, logo and favicon

Open `index.html` directly in a browser to preview locally.

## Publish on GitHub Pages

### Option A — GitHub Actions (recommended)

The repository includes `.github/workflows/pages.yml`. On every push to `main`
that touches `docs/`, it uploads `docs/` as a Pages artifact and deploys it.

1. Push the `docs/` folder and the workflow.
2. In GitHub: **Settings → Pages → Build and deployment**.
3. Set **Source** to **GitHub Actions**.
4. Run the workflow (or push a docs change).

The site appears at `https://<user>.github.io/<repo>/`.

### Option B — deploy from a branch

1. Push the repository to GitHub.
2. **Settings → Pages → Build and deployment**.
3. Set **Source** to **Deploy from a branch**.
4. Choose branch `main` and folder `/docs`, then save.

The `.nojekyll` file keeps GitHub Pages from running Jekyll, so the files are
served exactly as they are in this folder.

## Notes

- Links are relative, so the site works under a project path such as
  `/orbit_agent/` without changes.
- There are no external CDNs, fonts, or trackers. The site works offline.
- The theme follows the OS by default; readers can toggle it, and the choice is
  remembered in `localStorage`.
