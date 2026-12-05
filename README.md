# IntentFlow AI

IntentFlow AI is a React dashboard with a Playwright-controlled website preview. The preview displays the controlled browser's current viewport and forwards clicks, scrolling, Back, Forward, and Refresh actions to Playwright.

## Run locally

Install the frontend dependencies from the repository root:

```powershell
npm install
```

Install the Python dependencies and Playwright's Chromium browser:

```powershell
python -m pip install -r requirements.txt
python -m playwright install chromium
```

Put your Gemini settings in the `.env` file in the project root:

```dotenv
GEMINI_API_KEY=your-gemini-api-key
GEMINI_MODEL=gemini-3.8-flash
```

The checked-in `.env.example` shows the expected format. `.env` is ignored by Git; do not commit it or share its contents. Environment variables already set in PowerShell take precedence over values in `.env`.

Start the browser API in one terminal:

```powershell
npm run backend
```

Start the React dashboard in another terminal:

```powershell
npm run dev
```

Open the Vite URL shown in the terminal (normally `http://127.0.0.1:5173`). Enter an HTTP or HTTPS website address and choose **Load Website**. The browser API runs locally at `http://127.0.0.1:8000` and blocks private-network destinations.

The chat sends the user's prompt, recent conversation, and a short page-text/control-label snapshot to Gemini. Gemini returns a short, ordered workflow with a verification check for every step. The backend permits only clicks on unique, visible controls and navigation through matching links, checks each result against the live URL, title, visible text, or visible controls, and requires confirmation for consequential actions. If a step fails or cannot be verified, execution stops and the assistant may make one recovery-planning attempt, limited to 12 seconds, or give a clear fallback message.

## Permissions and privacy

- Entering a URL and choosing **Load Website** grants that HTTP(S) origin permission for the current backend session. Top-level navigation to another origin is blocked until that origin is loaded explicitly. Review and revoke active origin grants under **Settings**.
- URLs containing credentials and requests resolving to non-public IP addresses are rejected. The browser request guard checks destinations as they are requested, including redirects and subresources.
- Workflow controls are inspected before execution. Form submissions, controls in forms containing password/payment fields, and actions identified as consequential require the user's one-time confirmation. A sensitive action clicked directly in the screenshot browser is blocked and must go through the confirmation workflow.
- Before clicking a workflow target, the browser checks whether a visible overlay is intercepting it. For cookie-consent overlays, the assistant reports the blocked action, lists the consent controls it found, and offers only safe choices the site actually provides. It never automatically accepts optional cookies. Choosing customization opens the site's preferences for the user to adjust; the workflow retries the original action only after the overlay is dismissed, then verifies the result. The user can also leave the popup unchanged.
- Playwright uses a non-persistent browser context. Cookies and website session state remain in memory and are cleared when the backend stops or a site permission is revoked; they are not exported to a storage-state file. Page context sent to Gemini omits URL paths/query strings and redacts common credential/card values. Input values are not collected as page controls.
- SQLite audit history records timestamps, site origins, action categories, outcomes, and workflow step indexes only. It does not record prompts, target labels, page contents, screenshots, passwords, card numbers, or CVVs.
- The backend is intended to run locally on loopback and accepts browser-originated API mutations only from the local frontend origins configured in `backend/main.py`. These safeguards reduce risk but do not replace user review, site-specific authorization, or secure production deployment.

## AI feature demonstrations

- **Product comparison:** Load a product-listing page and ask “Compare these three shoes.” Gemini extracts up to three products, but every displayed value must be supported by an exact page-text evidence snippet. Missing details are shown as unavailable. The value recommendation uses only listed prices and ratings; when those are incomplete or incomparable, the app explains that limitation instead of guessing.
- **Warranty navigation:** Ask “Open the warranty claim page.” The browser workflow planner follows visible page controls, verifies each step, and asks for clarification or confirmation when needed.
- **Payment failure investigation:** Ask about a payment, then choose a sample transaction such as `IF-DEMO-1001`. The backend reads a seeded, local SQLite sandbox database and displays the stored error code, reason, and suggested next step. It does not call a live payment provider or access real payment accounts. The generated `intentflow_demo.sqlite3` file is ignored by Git.

Run the backend workflow and action-validation tests with:

```powershell
python -m unittest backend.test_main
```

## Project structure

```text
intentflow-ai/
├── frontend/
│   ├── src/
│   │   ├── components/
│   │   │   ├── ActionHistory.tsx
│   │   │   ├── ChatPanel.tsx
│   │   │   ├── Navbar.tsx
│   │   │   ├── WebsitePreview.tsx
│   │   │   └── WorkflowPanel.tsx
│   │   ├── App.tsx
│   │   ├── main.tsx
│   │   ├── types.ts
│   │   └── workflowUtils.ts
│   ├── package.json
│   └── vite.config.ts
├── backend/
│   ├── ai_engine.py
│   ├── browser_engine.py
│   ├── config.py
│   ├── database.py
│   ├── main.py
│   ├── permissions.py
│   ├── schemas.py
│   ├── test_main.py
│   └── workflow_engine.py
├── package.json
└── README.md
```

The root `package.json` manages the frontend npm workspace and provides the `dev`, `build`, `lint`, and `preview` scripts. The backend entrypoint is `backend.main:app`; its modules separate browser control, AI planning and extraction, permissions and verification, workflow orchestration, schemas, configuration, and SQLite operations. `.env` stays at the repository root so the backend can load it consistently.
