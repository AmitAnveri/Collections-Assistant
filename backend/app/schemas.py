from __future__ import annotations

from pydantic import BaseModel, Field

class QueryRequest(BaseModel):
    question: str = Field(min_length=1, max_length=2000)

class DraftEmailRequest(BaseModel):
    invoice_id: str = Field(min_length=1, max_length=64)

class LLMOutput(BaseModel):

    answer: str
    source_files: list[str] = Field(default_factory=list)

class Citation(BaseModel):
    source_file: str
    invoice_id: str | None = None
    snippet: str

class QueryResponse(BaseModel):
    answer: str
    citations: list[Citation] = Field(default_factory=list)
    confidence: float = 0.0
    fallback_triggered: bool = False
    fallback_reason: str | None = None

class EmailResponse(BaseModel):
    subject: str
    body: str
    grounded_facts: list[str] = Field(default_factory=list)
    fallback_triggered: bool = False
    fallback_reason: str | None = None

SCOPE_VIOLATION_TOKEN = "SCOPE_VIOLATION"
NO_DATA_MESSAGE = "I don't have that information in the available documents."
