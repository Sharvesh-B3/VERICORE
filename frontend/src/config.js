// `npm run dev` talks to the FastAPI backend by default.
// Set VITE_USE_MOCK_DATA=true to run fully offline against the bundled fixtures.
export const USE_MOCK_DATA = (import.meta.env.VITE_USE_MOCK_DATA ?? 'false') === 'true';
export const API_BASE = import.meta.env.VITE_API_BASE || 'http://localhost:8000';
export const MODEL_LABEL = 'gemini-3.8-flash';
