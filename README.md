# IntentFlow AI

IntentFlow AI is a React dashboard with a Playwright-controlled website preview. The preview displays the controlled browser's current viewport and forwards clicks, scrolling, Back, Forward, and Refresh actions to Playwright.

## Run locally

Install the frontend dependencies:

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

The chat sends the user's prompt, recent conversation, and a short page-text/control-label snapshot to Gemini. Gemini returns a structured intent and action plan; the backend only executes exact, visible page-control matches. Consequential actions require confirmation in the chat before execution.

Run the backend action-validation tests with:

```powershell
python -m unittest backend.test_main
```
