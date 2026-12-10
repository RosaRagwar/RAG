from datetime import datetime
from pydantic import BaseModel
from pydantic import ConfigDict
from pydantic import EmailStr, Field, field_validator


class ContactCreate(BaseModel):

    name: str

    email: EmailStr

    message: str


class ContactResponse(BaseModel):

    id: int
    name: str
    email: str
    message: str
    created_at: datetime

    model_config = ConfigDict(
        from_attributes=True
    )


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=2000)

    @field_validator("message")
    @classmethod
    def validate_message(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Message must not be blank")
        return value


class ChatSource(BaseModel):

    source: str


class ChatResponse(BaseModel):

    response: str

    sources: list[ChatSource] = Field(default_factory=list)