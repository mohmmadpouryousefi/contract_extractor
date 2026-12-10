from typing import Annotated, Literal

from pydantic import BaseModel, Field, WithJsonSchema

# Gemini ignores "const", so describe the literal as a one-value enum instead
Perpetual = Annotated[Literal["perpetual"], WithJsonSchema({"type": "string", "enum": ["perpetual"]})]


class Evidence[T](BaseModel):
    value: T | None = Field(description="Extracted value, or null if the contract does not state it")
    quote: str | None = Field(description="Exact sentence copied verbatim from the contract that supports the value; null if value is null")


class Party(BaseModel):
    name: str = Field(description="Full legal name exactly as written, e.g. 'PivX Corporation'")
    alias: str | None = Field(default=None, description="Defined short name in quotes, e.g. 'PivX'; null if none")


class PartialDate(BaseModel):
    year: int = Field(ge=1900, le=2100)
    month: int | None = Field(default=None, ge=1, le=12, description="null if the contract gives only the year")
    day: int | None = Field(default=None, ge=1, le=31, description="null if the contract does not give the day")


class ContractExtraction(BaseModel):
    parties: Evidence[list[Party]]
    agreement_date: Evidence[PartialDate]
    effective_date: Evidence[PartialDate]
    expiration_date: Evidence[PartialDate | Perpetual]
    governing_law: Evidence[str] = Field(description="Value: US state or country name only, e.g. 'New York'")
    termination_for_convenience: Evidence[bool] = Field(description="Value: true if a party may terminate without cause, false otherwise")