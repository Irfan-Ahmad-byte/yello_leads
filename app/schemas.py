from typing import List, Optional

from pydantic import BaseModel, HttpUrl


class ScrapeRequest(BaseModel):
	url: HttpUrl
	start_page: Optional[int] = None
	end_page: Optional[int] = None
	cookie: Optional[str] = None


class Lead(BaseModel):
	company_id: Optional[int] = None
	company_name: Optional[str] = None
	website: Optional[str] = None
	contact_number: Optional[str] = None
	mobile_phone: Optional[str] = None
	employees: Optional[str] = None
	email: Optional[str] = None
	company_url: Optional[str] = None


class ScrapeResponse(BaseModel):
	count: int
	leads: List[Lead]
