# Mini App

Frontend for the Telegram productivity planner. Built with React, TypeScript, Vite, and ESLint.

## Run locally

```powershell
cd web
npm install
npm run dev
```

Check the production build and lint rules with `npm run build` and `npm run lint`.

## Structure

The code follows Feature-Sliced Design layers:

- `app/` — application setup, providers, routing, global styles.
- `pages/` — dashboard, tasks, habits, and reflections screens.
- `widgets/` — page-level blocks such as navigation and the application shell.
- `features/` — user actions such as creating and editing a task.
- `entities/` — task, habit, and reflection types plus mock data APIs.
- `shared/` — reusable UI and date helpers.

The `entities/*/api` modules currently provide in-memory mock data. Replace them with the generated API client after backend endpoints are available; keep the page and entity types aligned with the backend DTOs. Data and settings entered in this prototype reset on reload and are not sent to the server.
