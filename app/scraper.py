from __future__ import annotations

import re
import time
import random
from typing import Dict, List, Optional, Tuple, Generator, Iterable

import httpx
from bs4 import BeautifulSoup

BASE_URL = "https://www.yello.ae"
HEADERS = {
	"User-Agent": (
		"Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
		"(KHTML, like Gecko) Chrome/141.0.0.0 Safari/537.36"
	),
	"Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
	"Accept-Language": "en-US,en;q=0.9,ur-PK;q=0.8,ur;q=0.7",
}

EMAIL_AJAX_HEADERS = {
	"X-Requested-With": "XMLHttpRequest",
	"Accept": "text/html, */*; q=0.01",
	"Sec-Fetch-Dest": "empty",
	"Sec-Fetch-Mode": "cors",
	"Sec-Fetch-Site": "same-origin",
	"Priority": "u=1, i",
}

EMAIL_REGEX = re.compile(r"[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}", re.IGNORECASE)


MIN_SLEEP_S = 0.4
MAX_SLEEP_S = 1.2

def _jitter_sleep() -> None:
	time.sleep(random.uniform(MIN_SLEEP_S, MAX_SLEEP_S))


def _with_cookie(headers: Dict[str, str], cookie: Optional[str]) -> Dict[str, str]:
	if cookie:
		return {**headers, "Cookie": cookie}
	return headers


def _absolute_url(href: str) -> str:
	if href.startswith("http://") or href.startswith("https://"):
		return href
	return f"{BASE_URL}{href}"


def _parse_company_id_from_url(url: str) -> Optional[int]:
	m = re.search(r"/company/(\d+)/", url)
	if not m:
		return None
	try:
		return int(m.group(1))
	except ValueError:
		return None


def _extract_info_text(block: BeautifulSoup, label: str) -> Optional[str]:
	for info in block.select("div.info"):
		label_el = info.select_one("div.label")
		if not label_el:
			continue
		if label_el.get_text(strip=True).lower() == label.lower():
			text_el = info.select_one("div.text") or info
			# Prefer anchor text if present
			anchor = text_el.select_one("a") if text_el else None
			text = anchor.get_text(strip=True) if anchor else text_el.get_text(strip=True) if text_el else None
			return text or None
	return None


def parse_list_page(html: str) -> List[str]:
	soup = BeautifulSoup(html, "lxml")
	company_urls: List[str] = []
	for cmp_div in soup.select("div.company"):
		a = cmp_div.select_one("h3 a")
		if not a:
			continue
		href = a.get("href")
		if not href:
			continue
		company_urls.append(_absolute_url(href))
	return company_urls


def parse_company_page(html: str, company_url: str) -> Dict[str, Optional[str]]:
	soup = BeautifulSoup(html, "lxml")
	root = soup.select_one("#company_item") or soup

	company_name_el = root.select_one("#company_name")
	company_name = company_name_el.get_text(strip=True) if company_name_el else None

	# Website
	website = None
	weblink = root.select_one(".weblinks a")
	if weblink:
		text = weblink.get_text(strip=True)
		website = text if text else weblink.get("href")
		if website and website.startswith("/redir/"):
			# Use anchor text instead of redir path
			website = text
		if website and not website.startswith("http"):
			website = f"http://{website}"

	contact_number = _extract_info_text(root, "Contact number")
	mobile_phone = _extract_info_text(root, "Mobile phone")
	employees = None
	# Employees sometimes live under .extra_info > .info blocks with label 'Employees'
	extra = root.select_one(".extra_info") or root
	employees = _extract_info_text(extra, "Employees") or _extract_info_text(root, "Employees")

	return {
		"company_name": company_name,
		"website": website,
		"contact_number": contact_number,
		"mobile_phone": mobile_phone,
		"employees": employees,
		"company_url": company_url,
	}


def fetch_email_for_company(client: httpx.Client, company_id: int, referer_url: str, cookie: Optional[str] = None) -> Optional[str]:
	ajax_url = f"{BASE_URL}/getlogin/email:{company_id}"
	headers = _with_cookie({**HEADERS, **EMAIL_AJAX_HEADERS, "Referer": referer_url}, cookie)
	# Try up to 3 times with small backoff and one cookie refresh via referer page
	for attempt in range(1, 4):
		try:
			_jitter_sleep()
			resp = client.get(ajax_url, headers=headers, timeout=30)
			resp.raise_for_status()
			text = resp.text
			# Try to find email in the expected h3 or anywhere
			soup = BeautifulSoup(text, "lxml")
			email_h3 = soup.select_one(".login_message h3")
			if email_h3:
				candidate = email_h3.get_text(strip=True)
				if EMAIL_REGEX.search(candidate):
					return candidate
			# Fallback regex
			m = EMAIL_REGEX.search(text)
			if m:
				return m.group(0)
		except httpx.HTTPError:
			pass
		# Refresh cookie/session once after first failure
		if attempt == 1:
			try:
				_jitter_sleep()
				client.get(referer_url, headers=_with_cookie(HEADERS, cookie), timeout=30)
			except httpx.HTTPError:
				pass
		time.sleep(0.6 * attempt)
	return None


def _build_page_url(template_url: str, page_number: int) -> str:
	# Expect input like https://www.yello.ae/category/estate-agents/4
	# We will replace the trailing number with page_number if present, otherwise append
	m = re.search(r"^(.*?/)(\d+)(/?)$", template_url.rstrip("/"))
	if m:
		prefix = m.group(1)
		return f"{prefix}{page_number}"
	# If there is no trailing number, just append
	if template_url.endswith("/"):
		return f"{template_url}{page_number}"
	return f"{template_url}/{page_number}"


def _build_page_urls(start_url: str, start_page: Optional[int], end_page: Optional[int]) -> List[str]:
	if start_page is None and end_page is None:
		return [start_url]
	sp = start_page or 1
	ep = end_page or sp
	if ep < sp:
		sp, ep = ep, sp
	return [_build_page_url(start_url, p) for p in range(sp, ep + 1)]


def scrape(start_url: str, start_page: Optional[int] = None, end_page: Optional[int] = None, cookie: Optional[str] = None) -> List[Dict[str, Optional[str]]]:
	results: List[Dict[str, Optional[str]]] = []
	with httpx.Client(headers=_with_cookie(HEADERS, cookie), follow_redirects=True, timeout=30) as client:
		# Determine page range
		page_urls = _build_page_urls(start_url, start_page, end_page)

		for list_url in page_urls:
			try:
				_jitter_sleep()
				list_resp = client.get(list_url)
				list_resp.raise_for_status()
				company_urls = parse_list_page(list_resp.text)
			except httpx.HTTPError:
				continue

			for company_url in company_urls:
				try:
					_jitter_sleep()
					cmp_resp = client.get(company_url)
					cmp_resp.raise_for_status()
					info = parse_company_page(cmp_resp.text, company_url)

					company_id = _parse_company_id_from_url(company_url)
					email: Optional[str] = None
					if company_id is not None:
						try:
							email = fetch_email_for_company(client, company_id, referer_url=company_url, cookie=cookie)
						except httpx.HTTPError:
							email = None

					lead = {
						"company_id": company_id,
						"company_name": info.get("company_name"),
						"website": info.get("website"),
						"contact_number": info.get("contact_number"),
						"mobile_phone": info.get("mobile_phone"),
						"employees": info.get("employees"),
						"email": email,
						"company_url": company_url,
					}
					results.append(lead)
				except httpx.HTTPError:
					continue
	return results


def scrape_stream(start_url: str, start_page: Optional[int] = None, end_page: Optional[int] = None, cookie: Optional[str] = None) -> Generator[Tuple[str, Dict[str, Optional[str]]], None, None]:
	with httpx.Client(headers=_with_cookie(HEADERS, cookie), follow_redirects=True, timeout=30) as client:
		# Build list of company URLs first to know total
		yield ("log", {"message": "List pages fetch ho rahe hain..."})
		page_urls = _build_page_urls(start_url, start_page, end_page)
		company_urls: List[str] = []
		for list_url in page_urls:
			yield ("log", {"message": f"Fetching list: {list_url}"})
			try:
				_jitter_sleep()
				list_resp = client.get(list_url)
				list_resp.raise_for_status()
				urls = parse_list_page(list_resp.text)
				company_urls.extend(urls)
			except httpx.HTTPError:
				yield ("log", {"message": f"Failed list: {list_url}"})
				continue

		total = len(company_urls)
		yield ("meta", {"total": total, "pages": len(page_urls)})
		count = 0
		for company_url in company_urls:
			count += 1
			yield ("log", {"message": f"Company {count}/{total}: {company_url}"})
			try:
				_jitter_sleep()
				cmp_resp = client.get(company_url)
				cmp_resp.raise_for_status()
				info = parse_company_page(cmp_resp.text, company_url)

				company_id = _parse_company_id_from_url(company_url)
				email: Optional[str] = None
				if company_id is not None:
					yield ("log", {"message": f"Email fetch try: company_id={company_id}"})
					try:
						email = fetch_email_for_company(client, company_id, referer_url=company_url, cookie=cookie)
						if email:
							yield ("log", {"message": f"Email found: {email}"})
						else:
							yield ("log", {"message": "Email not found"})
					except httpx.HTTPError:
						yield ("log", {"message": "Email request failed"})
						email = None

				lead = {
					"company_id": company_id,
					"company_name": info.get("company_name"),
					"website": info.get("website"),
					"contact_number": info.get("contact_number"),
					"mobile_phone": info.get("mobile_phone"),
					"employees": info.get("employees"),
					"email": email,
					"company_url": company_url,
				}
				yield ("lead", lead)
				yield ("progress", {"current": count, "total": total})
			except httpx.HTTPError:
				yield ("log", {"message": f"Failed company: {company_url}"})
				continue
		yield ("done", {"count": total})
