from pydantic import BaseModel


class CompanyListingImport(BaseModel):
    import_id: str
    source_type: str
    company_name: str | None = None
    received_at: str
    permission_reference: str
    row_count: int
    valid_row_count: int
    status: str
