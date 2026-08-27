from pydantic import BaseModel


class RowValidationError(BaseModel):
    row_number: int
    field: str
    code: str
    message: str
