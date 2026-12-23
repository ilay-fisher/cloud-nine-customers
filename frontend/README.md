# CloudNine UX dashboard

## Commands

```bash
npm ci
npm run dev
npm run lint
npm test        # node --test on TypeScript files; needs Node 22.18 or newer
npm run build
```

## Environment variables

All optional at build time: `VITE_API_URL`, `VITE_AWS_REGION`, `VITE_USER_POOL_CLIENT_ID` (required for sign-in to work), `VITE_DEMO_URL`.

`VITE_REPORTS_BASE_URL` was removed. The reports bucket is private: screenshots and video load only from the presigned `screenshotUrl` / `videoUrl` returned by `GET /jobs/{id}`, which last at most one hour. When one fails to load the dashboard refetches the job once, then shows an "unavailable" message with a Retry button.

---

# React + TypeScript + Vite

This template provides a minimal setup to get React working in Vite with HMR and some Oxlint rules.

Currently, two official plugins are available:

- [@vitejs/plugin-react](https://github.com/vitejs/vite-plugin-react/blob/main/packages/plugin-react) uses [Oxc](https://oxc.rs)
- [@vitejs/plugin-react-swc](https://github.com/vitejs/vite-plugin-react/blob/main/packages/plugin-react-swc) uses [SWC](https://swc.rs/)

## React Compiler

The React Compiler is not enabled on this template because of its impact on dev & build performances. To add it, see [this documentation](https://react.dev/learn/react-compiler/installation).

## Expanding the Oxlint configuration

If you are developing a production application, we recommend enabling type-aware lint rules by installing `tsrs` and editing `.oxlintrc.json`:

```json
{
  "$schema": "./node_modules/oxlint/configuration_schema.json",
  "plugins": ["react", "typescript", "oxc"],
  "options": {
    "typeAware": true
  },
  "rules": {
    "react/rules-of-hooks": "error",
    "react/only-export-components": ["warn", { "allowConstantExport": true }]
  }
}
```

See the [Oxlint rules documentation](https://oxc.rs/docs/guide/usage/linter/rules) for the full list of rules and categories.
