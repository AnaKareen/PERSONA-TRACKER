from fastapi import FastAPI, HTTPException, BackgroundTasks
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from pydantic import BaseModel
from typing import Optional
import sqlite3
import json
import requests
from bs4 import BeautifulSoup
import time
import os
from urllib.parse import urlparse

app = FastAPI(title="PersonaTracker API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

DB_PATH = "persona_tracker.db"
SERPER_KEY = "8a481f33bef54c4b9b77bc0f66b0dc883d6fef4f"

# ─── Database Setup ───────────────────────────────────────────────────────────

def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    conn = get_db()
    conn.execute("""
        CREATE TABLE IF NOT EXISTS searches (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            query TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            result_count INTEGER DEFAULT 0
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS results (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            search_id INTEGER NOT NULL,
            title TEXT,
            url TEXT,
            domain TEXT,
            description TEXT,
            image_url TEXT,
            extra_data TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (search_id) REFERENCES searches(id) ON DELETE CASCADE
        )
    """)
    conn.commit()
    conn.close()

init_db()

# ─── Scraping Logic ───────────────────────────────────────────────────────────

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Accept-Language": "es-MX,es;q=0.9,en;q=0.8",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
}

def google_search(query: str, num_results: int = 10) -> list[dict]:
    """Search using Serper.dev API."""
    try:
        resp = requests.post(
            "https://google.serper.dev/search",
            headers={
                "X-API-KEY": SERPER_KEY,
                "Content-Type": "application/json"
            },
            json={"q": query, "num": num_results, "hl": "es", "gl": "mx"},
            timeout=10
        )
        data = resp.json()
        results = []
        for r in data.get("organic", []):
            results.append({
                "url": r.get("link", ""),
                "title": r.get("title", ""),
                "description": r.get("snippet", ""),
                "domain": urlparse(r.get("link", "")).netloc.replace("www.", ""),
            })
        return results[:num_results]
    except Exception as e:
        print(f"Serper error: {e}")
        return []

def scrape_page(url: str) -> dict:
    """Visit a page and extract extra info: image, meta tags, etc."""
    data = {"image_url": None, "extra": {}}
    try:
        resp = requests.get(url, headers=HEADERS, timeout=8, allow_redirects=True)
        if resp.status_code != 200:
            return data

        soup = BeautifulSoup(resp.text, "html.parser")

        # OG image
        og_img = soup.select_one('meta[property="og:image"]')
        if og_img:
            data["image_url"] = og_img.get("content")

        # Twitter image fallback
        if not data["image_url"]:
            tw_img = soup.select_one('meta[name="twitter:image"]')
            if tw_img:
                data["image_url"] = tw_img.get("content")

        # Extra meta
        og_desc = soup.select_one('meta[property="og:description"]')
        og_type = soup.select_one('meta[property="og:type"]')
        keywords = soup.select_one('meta[name="keywords"]')

        if og_desc:
            data["extra"]["og_description"] = og_desc.get("content", "")
        if og_type:
            data["extra"]["og_type"] = og_type.get("content", "")
        if keywords:
            data["extra"]["keywords"] = keywords.get("content", "")

        # Social media specific
        if "linkedin.com" in url:
            data["extra"]["platform"] = "LinkedIn"
        elif "twitter.com" in url or "x.com" in url:
            data["extra"]["platform"] = "Twitter/X"
        elif "facebook.com" in url:
            data["extra"]["platform"] = "Facebook"
        elif "instagram.com" in url:
            data["extra"]["platform"] = "Instagram"
        elif "wikipedia.org" in url:
            data["extra"]["platform"] = "Wikipedia"
            para = soup.select_one("div.mw-parser-output > p:not(.mw-empty-elt)")
            if para:
                data["extra"]["wikipedia_summary"] = para.get_text(strip=True)[:400]

    except Exception as e:
        print(f"Scrape error for {url}: {e}")

    return data

# ─── Models ──────────────────────────────────────────────────────────────────

class SearchRequest(BaseModel):
    query: str
    num_results: Optional[int] = 10
    deep_scrape: Optional[bool] = True

# ─── Routes ──────────────────────────────────────────────────────────────────

@app.post("/api/search")
def create_search(req: SearchRequest):
    if not req.query.strip():
        raise HTTPException(400, "Query cannot be empty")

    raw_results = google_search(req.query, req.num_results)

    if not raw_results:
        raise HTTPException(503, "No se pudieron obtener resultados. Intenta de nuevo.")

    conn = get_db()
    try:
        cur = conn.execute(
            "INSERT INTO searches (query, result_count) VALUES (?, ?)",
            (req.query.strip(), len(raw_results))
        )
        search_id = cur.lastrowid

        saved_results = []
        for r in raw_results:
            extra_data = {}
            image_url = None

            if req.deep_scrape:
                page_data = scrape_page(r["url"])
                image_url = page_data["image_url"]
                extra_data = page_data["extra"]
                time.sleep(0.3)

            conn.execute("""
                INSERT INTO results (search_id, title, url, domain, description, image_url, extra_data)
                VALUES (?, ?, ?, ?, ?, ?, ?)
            """, (
                search_id,
                r["title"],
                r["url"],
                r["domain"],
                r["description"],
                image_url,
                json.dumps(extra_data)
            ))

            saved_results.append({
                "title": r["title"],
                "url": r["url"],
                "domain": r["domain"],
                "description": r["description"],
                "image_url": image_url,
                "extra_data": extra_data,
            })

        conn.commit()
        return {
            "search_id": search_id,
            "query": req.query,
            "result_count": len(saved_results),
            "results": saved_results
        }
    finally:
        conn.close()


@app.get("/api/searches")
def list_searches():
    conn = get_db()
    rows = conn.execute(
        "SELECT * FROM searches ORDER BY created_at DESC"
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


@app.get("/api/searches/{search_id}")
def get_search(search_id: int):
    conn = get_db()
    search = conn.execute(
        "SELECT * FROM searches WHERE id = ?", (search_id,)
    ).fetchone()

    if not search:
        raise HTTPException(404, "Search not found")

    results = conn.execute(
        "SELECT * FROM results WHERE search_id = ? ORDER BY id",
        (search_id,)
    ).fetchall()
    conn.close()

    results_list = []
    for r in results:
        d = dict(r)
        d["extra_data"] = json.loads(d["extra_data"] or "{}")
        results_list.append(d)

    return {
        **dict(search),
        "results": results_list
    }


@app.delete("/api/searches/{search_id}")
def delete_search(search_id: int):
    conn = get_db()
    conn.execute("DELETE FROM results WHERE search_id = ?", (search_id,))
    conn.execute("DELETE FROM searches WHERE id = ?", (search_id,))
    conn.commit()
    conn.close()
    return {"ok": True}


@app.delete("/api/results/{result_id}")
def delete_result(result_id: int):
    conn = get_db()
    conn.execute("DELETE FROM results WHERE id = ?", (result_id,))
    conn.commit()
    conn.close()
    return {"ok": True}


@app.get("/api/export/{search_id}")
def export_search(search_id: int):
    return get_search(search_id)


# Serve frontend
frontend_path = os.path.join(os.path.dirname(__file__), "frontend")
if os.path.exists(frontend_path):
    app.mount("/static", StaticFiles(directory=frontend_path), name="static")

    @app.get("/")
    def serve_frontend():
        return FileResponse(os.path.join(frontend_path, "index.html"))


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)