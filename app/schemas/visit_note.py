"""Visit note Pydantic schemas."""
from datetime import datetime
from pydantic import BaseModel, Field, model_validator


class VisitNoteUpsert(BaseModel):
    diagnosis: str = Field("", max_length=2000)
    prescription: str = Field("", max_length=4000)
    notes: str = Field("", max_length=4000)

    @model_validator(mode="after")
    def not_all_empty(self):
        if not (self.diagnosis.strip() or self.prescription.strip() or self.notes.strip()):
            raise ValueError("At least one of diagnosis, prescription or notes is required.")
        return self


class VisitNoteResponse(BaseModel):
    appointment_id: int
    diagnosis: str
    prescription: str
    notes: str
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}