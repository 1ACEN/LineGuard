# LineGuard frontend

The website presents the five-scene boiler story at `/`. The Command Centre is at `/app/overview`, the presenter walkthrough at `/demo`, the case study at `/engineering`, and the boiler and reactor animations at `/equipment`.

## Run locally

Use Node.js 24 and run the following from `frontend/`.

```powershell
npm ci
npm run dev
```

Open the address Vite prints. For routine starts, run `npm run dev`. If you need to reinstall dependencies, stop any LineGuard dev or preview server with Ctrl+C before running `npm ci`. On Windows a running server can hold the Rolldown native module open.

The recorded demo uses bundled data and works with both Python services turned off. To connect the Command Centre to the active release, start the existing services in separate terminals from the repository root.

```powershell
.\.venv\Scripts\python.exe -m uvicorn lineguard.service:app --host 127.0.0.1 --port 8765
.\.venv\Scripts\python.exe -m uvicorn lineguard.telemetry:app --host 127.0.0.1 --port 8766
```

Choose **Connect local API** in the Command Centre. The site checks the model version, source and replay clock. A retrained release must also match the captured source checksum, forecast method, horizon, input length and replay length.

## Data and assets

- [Recorded fixture manifest](public/demo/manifest.json) identifies the LG-D01 source, capture date, model and report commit. The source archive is CC0. The measured excerpts preserve missing values and use the source clock without assigning a time zone. Experimental reactor readings are simulated.
- A recorded reference sample, four reliability scenarios and three historical excursions were captured from the repository service. Rebuild the package with `python frontend/scripts/capture_demo.py` from the repository root with the model artifacts and LG-D01 archive present. Set `$env:PYTHONPATH = (Get-Location).Path` for the capture script when the project is available only through the checkout.
- At sample 300, open **Reliability** and choose **+2 °C offset** to test a sustained temperature jump. Restore historical input to see the adaptive 90% interval. The [follow-up study](../reports/followup.md) explains the onset and reference checks. Run `python -m scripts.calibrate_recording` after recapturing the demo to regenerate the interval widths and offset alerts.
- [Media manifest](public/media/manifest.json) lists original models, silent films, camera framing and font and icon attribution. The conceptual model and the two films use the same Three.js boiler geometry. Rebuild the films by running `node scripts/render_films.mjs` from `frontend/` with Chrome or Playwright Chromium and FFmpeg installed.
- Static hosting needs SPA rewrites for `/app/*`, `/demo`, `/engineering/*`, and `/equipment`. The bundled `_redirects` file is suitable for hosts that support that syntax. Connected mode additionally requires the same-origin allowlisted routes in `vite.config.ts`. With static hosting alone, the site opens in recorded mode. Keep the previous build and its matching capture together for rollback.

## Verify

Run `npm run build` and `npm test`. On Windows the tests use installed Chrome. On other platforms, install Playwright Chromium with `npx playwright install chromium`. Set `BROWSER_CHANNEL` to use another installed channel or `PLAYWRIGHT_CHROMIUM_EXECUTABLE` to specify a local Chromium executable. Set `LINEGUARD_API=1` to also test live replay, the calculator, and failure recovery against the local services.
