# Yello Leads Scraper (FastAPI)

Python FastAPI app jo `yello.ae` se category page par listed companies ki leads scrape karta hai: company name, website, contact number, mobile phone, employees, aur email (AJAX endpoint se). Frontend isi app ke andar simple form + table + CSV download deta hai.

## Requirements
- Python 3.13 (ya compatible 3.10+)
- Linux/macOS/WSL recommended

## Setup
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## Run
```bash
source .venv/bin/activate
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```
Open: `http://localhost:8000/`

## Frontend Use
1. Category URL paste karein (e.g. `https://www.yello.ae/category/estate-agents/4`).
2. Scrape button press karein.
3. Results table nazar aayegi. CSV ke liye "Download CSV" link use karein.

## API
- POST `/api/scrape`
  - Body:
    ```json
    { "url": "https://www.yello.ae/category/estate-agents/4" }
    ```
  - Response:
    ```json
    {
      "count": 12,
      "leads": [
        {
          "company_id": 349940,
          "company_name": "Group Seven Properties LLC",
          "website": "www.group7properties.com",
          "contact_number": "04 363 9777",
          "mobile_phone": "052 666 7728",
          "employees": "26-50",
          "email": "contact@group7properties.com",
          "company_url": "https://www.yello.ae/company/349940/group-seven-properties-llc"
        }
      ]
    }
    ```

- GET `/api/scrape/csv?url=...`
  - `text/csv` attachment return karta hai.

## Notes
- App single list page scrape karta hai (pagination handle nahi karta by design). Agar zarurat ho to pagination support add ki ja sakti hai.
- Email ke liye AJAX endpoint `https://www.yello.ae/getlogin/email:{company_id}` hit hota hai, `Referer` company page hota hai, aur `X-Requested-With: XMLHttpRequest` header set hota hai.
- Agar site Cloudflare ya rate-limits apply kare to timeout/empty email ho sakta hai. Slowdown, retries, aur proxy support future enhancement mein add kiye ja sakte hain.
- Sirf public data ke liye istemal karein. Site ki Terms of Service ka ehtiraam karein.
