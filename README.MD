# 🔎 PersonaTracker

App web para buscar y guardar información pública de personas en internet.

## ¿Qué hace?
- Buscas un nombre en la app
- Scrapea Google y obtiene los primeros N resultados
- Visita cada página y extrae: título, descripción, imágenes, meta tags, datos de redes sociales
- Guarda todo en una base de datos SQLite local
- Puedes eliminar búsquedas o resultados individuales
- Puedes exportar como JSON

---

## Instalación rápida

### 1. Requisitos
- Python 3.10+
- pip

### 2. Instalar dependencias

```bash
cd backend
pip install -r requirements.txt
```

### 3. Levantar el servidor

```bash
cd backend
python main.py
```

La app estará disponible en: **http://localhost:8000**

---

## Estructura del proyecto

```
persona-tracker/
├── backend/
│   ├── main.py              ← API FastAPI + scraping + SQLite
│   ├── requirements.txt
│   └── persona_tracker.db   ← se crea automáticamente
└── frontend/
    └── index.html           ← interfaz completa
```

---

## API Endpoints

| Método | Endpoint | Descripción |
|--------|----------|-------------|
| POST | `/api/search` | Nueva búsqueda |
| GET | `/api/searches` | Listar búsquedas |
| GET | `/api/searches/{id}` | Ver búsqueda con resultados |
| DELETE | `/api/searches/{id}` | Eliminar búsqueda completa |
| DELETE | `/api/results/{id}` | Eliminar un resultado |
| GET | `/api/export/{id}` | Exportar como JSON |

### Body de POST /api/search
```json
{
  "query": "Elon Musk",
  "num_results": 10,
  "deep_scrape": true
}
```
- `deep_scrape: true` → visita cada URL para extraer imágenes y meta tags (más lento, más datos)
- `deep_scrape: false` → solo usa los resultados de Google (más rápido)

---

## Notas importantes

- Los resultados dependen de lo que Google muestre. Google puede limitar las búsquedas automatizadas — si falla, espera unos minutos.
- El scraping de páginas individuales puede fallar en sitios con protección anti-bot (LinkedIn, por ejemplo).
- La base de datos se crea en `backend/persona_tracker.db` automáticamente.

---

## Próximos pasos sugeridos

- Agregar autenticación básica
- Integrar APIs pagas como SerpAPI o Serper.dev para resultados más confiables
- Agregar exportación a CSV/Excel
- Programar búsquedas recurrentes con alertas de cambios