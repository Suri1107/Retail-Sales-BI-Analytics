# Frontend Dashboard Reference

Source root: `dashboard/src/`.

- **Auth & API Client:** `context/AuthContext.tsx` (JWT + tenant selection in `localStorage`), `services/api.ts` (Axios client targeting `/api/v1`)
- **Core Tabs (`components/tabs/`):** `OverviewTab`, `TrendsTab`, `ProductsTab` (including Affinity Pairs section), `CustomersTab`, `GeographyTab`, `CancellationsTab`, `DataQualityTab` (including Quarantined Exceptions log)
- **Feature Views (`components/views/`):**
  - `DataManagementViews.tsx` — CSV/XLSX drag-and-drop upload, Medallion pipeline trigger, manifest history, admin activation
  - `MachineLearningViews.tsx` — Preliminary heuristic ML overview, forecast, RFM segmentation, purchase propensity, recommendations
  - `SalesViews.tsx`, `ProductViews.tsx`, `CustomerViews.tsx`, `ReportsViews.tsx`, `AdminViews.tsx`
