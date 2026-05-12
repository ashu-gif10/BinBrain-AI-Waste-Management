# AI Smart Waste Management (React + Vite + Express)

This project now uses:
- `React + Vite` frontend
- `Express + Multer + SQLite3` backend API
- Primary classes only: `Biodegradable`, `Recyclable`, `Hazardous`
- Secondary material types: `Plastic`, `Organic`, `Paper`, `Metal`

## 1) Install dependencies

```powershell
npm install
```

## 2) Start backend API

```powershell
npm run dev:api
```

API runs at `http://localhost:5099` with:
- `POST /api/predict` (multipart/form-data, field: `image`)
- `GET /api/health`
- `GET /api/predictions`

## 3) Start frontend

```powershell
npm run dev
```

Frontend runs at `http://localhost:5173`.
`vite.config.js` proxies `/api` and `/uploads` to `http://localhost:5099`, so frontend calls should use relative URLs like `/api/predict`.

## 4) Supported upload formats

- `jpg`
- `jpeg`
- `png`
- `webp`

## 5) Expected prediction response

```json
{
  "success": true,
  "message": "Prediction completed successfully.",
  "prediction": "Biodegradable",
  "primary_class": "Biodegradable",
  "material_type": "Organic",
  "confidence": "96%",
  "confidenceScore": 0.96
}
```

## Notes

- Uploads are stored in `backend/uploads` and old files are auto-pruned.
- SQLite database is stored at `backend/data/predictions.db`.
