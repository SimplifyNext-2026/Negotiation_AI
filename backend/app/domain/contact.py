from pydantic import BaseModel


class Contact(BaseModel):
    contact_id: str
    listing_id: str
    name: str
    type: str
    phone: str
    whatsapp_available: bool
    source: str = "COMPANY_APPROVED_CSV"
