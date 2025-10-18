from __future__ import annotations

import csv
import io
import json
from pathlib import Path
from typing import List, Optional

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles

try:
	from .schemas import Lead, ScrapeRequest, ScrapeResponse
	from .scraper import scrape, scrape_stream
except Exception:
	import os
	import sys
	sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
	from app.schemas import Lead, ScrapeRequest, ScrapeResponse
	from app.scraper import scrape, scrape_stream

BASE_DIR = Path(__file__).resolve().parent.parent
STATIC_DIR = BASE_DIR / "static"
INDEX_FILE = STATIC_DIR / "index.html"

app = FastAPI(title="Yello Leads Scraper", version="1.3.0")

# Serve static files
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


@app.get("/", response_class=FileResponse)
def root_index():
	if INDEX_FILE.exists():
		return FileResponse(str(INDEX_FILE))
	raise HTTPException(status_code=404, detail="index.html not found")


@app.post("/api/scrape", response_model=ScrapeResponse)
def api_scrape(payload: ScrapeRequest):
	try:
		leads_data = scrape(
			start_url=str(payload.url),
			start_page=payload.start_page,
			end_page=payload.end_page,
			cookie=payload.cookie,
		)
		leads: List[Lead] = [Lead(**item) for item in leads_data]
		return ScrapeResponse(count=len(leads), leads=leads)
	except Exception as exc:
		raise HTTPException(status_code=500, detail=str(exc))


@app.get("/api/scrape/csv")
def api_scrape_csv(
	url: str = Query(..., description="Category/list URL from yello.ae"),
	start_page: Optional[int] = Query(None, ge=1),
	end_page: Optional[int] = Query(None, ge=1),
	cookie: Optional[str] = Query(None, description="Cookie header to send"),
):
	try:
		leads_data = scrape(url, start_page=start_page, end_page=end_page, cookie=cookie)
		if not leads_data:
			return StreamingResponse(iter([]), media_type="text/csv")

		output = io.StringIO()
		fieldnames = [
			"company_id",
			"company_name",
			"website",
			"contact_number",
			"mobile_phone",
			"employees",
			"email",
			"company_url",
		]
		writer = csv.DictWriter(output, fieldnames=fieldnames)
		writer.writeheader()
		for row in leads_data:
			writer.writerow({key: (row.get(key) or "") for key in fieldnames})

		output.seek(0)
		headers = {"Content-Disposition": "attachment; filename=leads.csv"}
		return StreamingResponse(iter([output.getvalue()]), media_type="text/csv", headers=headers)
	except Exception as exc:
		raise HTTPException(status_code=500, detail=str(exc))


@app.get("/api/scrape/stream")
def api_scrape_stream(
	url: str = Query(..., description="Category/list URL from yello.ae"),
	start_page: Optional[int] = Query(None, ge=1),
	end_page: Optional[int] = Query(None, ge=1),
	cookie: Optional[str] = Query(None, description="Cookie header to send"),
):
	def event_gen():
		for ev_type, payload in scrape_stream(url, start_page=start_page, end_page=end_page, cookie=cookie):
			obj = {"type": ev_type, "data": payload}
			yield json.dumps(obj) + "\n"

	return StreamingResponse(event_gen(), media_type="application/x-ndjson")


# Dev entrypoint: uvicorn app.main:app --reload --port 8000

if __name__ == "__main__":
	import uvicorn
	uvicorn.run("app.main:app", host="0.0.0.0", port=8005, reload=True)
