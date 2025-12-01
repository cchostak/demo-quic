from pydantic import BaseModel, Field
from typing import Optional


class AliasPayload(BaseModel):
    alias: str = Field(..., example="alice")


class FriendPayload(BaseModel):
    alias: str = Field(..., example="alice")
    friend: str = Field(..., example="bob")


class MessagePayload(BaseModel):
    alias: str = Field(..., example="alice")
    to: str = Field(..., example="bob")
    body: str = Field(..., example="Hello over QUIC!")
    transport: Optional[str] = Field(default=None, example="http")
