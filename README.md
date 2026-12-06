# Daymark — Personal Smart To-Do

Daymark is a cross-device task planner built with Next.js and FastAPI. Task dates are stored as UTC timestamps; the default display timezone is `Asia/Kathmandu`. The API includes password authentication, task/category/reminder storage, push subscription management, an idempotent reminder worker and Web Push delivery.

## Local development

1. Copy `.env.example` to `.env` and set a long `JWT_SECRET`. To enable push, generate VAPID keys with `npx web-push generate-vapid-keys`, then set both keys and `VAPID_SUBJECT`.
2. Start the API: `cd backend`, create/activate a Python virtual environment, `pip install -r requirements.txt`, then `uvicorn app.main:app --reload`.
3. Start the frontend in another terminal: `cd frontend`, `npm install`, then `npm run dev`.
4. Create an account at `http://localhost:3000`. The API defaults to `http://localhost:8000` and creates the SQLite schema on first launch.

## Deployment and push requirements

Deploy the frontend and API on HTTPS origins, configure `NEXT_PUBLIC_API_URL`, `FRONTEND_ORIGIN`, and the secret environment values, and use PostgreSQL via `DATABASE_URL` for a multi-instance deployment. Keep exactly one scheduler worker running continuously (or run `python -m app.worker` as a separate always-on process). It records each processed reminder so normal repeated polling does not send it again. Do not run multiple scheduler workers against the same database. Never place the VAPID private key or JWT secret in frontend variables.

Web Push delivery while the PWA is closed depends on the browser push service, valid subscription, device connectivity, OS/browser notification permissions, and background execution policy. Delivery is not possible while a device is offline or switched off and is not guaranteed if notifications or background activity are restricted. VAPID private keys must remain on the server. Set CORS to the deployed frontend origin. Back up the database and use a managed database and monitored worker in production.

Install on Android by opening the HTTPS site in Chrome and choosing **Install app** or **Add to Home screen**. In-app notification permission and subscription management are available in Settings. The service worker caches the app shell; task edits need a server connection and are not queued offline.

## Included functionality and next steps

The current implementation includes account registration/login, personal preferences, task CRUD and completion, seeded/custom categories, exact-time and advance reminders, daily/weekly/monthly recurrence, snooze, protected push subscriptions, a due-reminder scheduler, an installable manifest/service worker, task dashboard, a monthly calendar, Pomodoro focus timer, and weekly analytics API. Run the API and frontend on their separate development servers. Browser delivery and Android installation require manual permission and HTTPS deployment respectively.

Known scope limits: deadline timestamps can be stored but do not yet generate approaching-deadline alerts; habits support daily check-ins but not streak calculations or completion-history views; custom recurrence, drag-and-drop scheduling, month-level analytics, and offline queued edits are not implemented. The dashboard’s weekly bars are illustrative. A notification is marked processed after one delivery attempt; transient push-service failures are logged but not retried automatically. Production operations should monitor `notification_logs` and the worker. Configure one worker process and test delivery with real Android/browser subscriptions before relying on it.
