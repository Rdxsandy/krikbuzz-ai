from typing import Literal

from pydantic import BaseModel, EmailStr, Field, field_validator, model_validator

Bucket = Literal["0-5", "6-10", "11+"]


class Signup(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=72)
    name: str = Field(min_length=1, max_length=120)

    @field_validator("password")
    @classmethod
    def password_bytes(cls, value):
        if len(value.encode("utf-8")) > 72:
            raise ValueError("Password must be at most 72 bytes")
        return value

    @field_validator("name")
    @classmethod
    def clean_name(cls, value):
        if not value.strip():
            raise ValueError("Name is required")
        return value.strip()


class Login(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=72)

    @field_validator("password")
    @classmethod
    def password_bytes(cls, value):
        if len(value.encode("utf-8")) > 72:
            raise ValueError("Password must be at most 72 bytes")
        return value


class Delivery(BaseModel):
    batter: str = Field(default="Batter", min_length=1, max_length=100)
    non_striker: str = Field(default="Non-striker", min_length=1, max_length=100)
    bowler: str = Field(default="Bowler", min_length=1, max_length=100)
    runs_batter: int = Field(default=0, ge=0, le=6)
    runs_extras: int = Field(default=0, ge=0, le=10)
    extra_type: Literal["wide", "noball", "bye", "legbye"] | None = None
    is_wicket: bool = False
    wicket_type: str | None = Field(default=None, max_length=30)
    player_out: str | None = Field(default=None, max_length=100)

    @model_validator(mode="after")
    def validate_delivery(self):
        if bool(self.runs_extras) != bool(self.extra_type):
            raise ValueError("Extras and extra_type must be provided together")
        if self.extra_type in ("wide", "bye", "legbye") and self.runs_batter:
            raise ValueError("Wides, byes and leg-byes cannot credit batter runs")
        if self.is_wicket and not self.wicket_type:
            raise ValueError("A wicket requires wicket_type")
        if self.is_wicket and self.extra_type == "wide" and self.wicket_type not in ("stumped", "run-out", "hit-wicket"):
            raise ValueError("Invalid wicket on a wide")
        if self.is_wicket and self.extra_type == "noball" and self.wicket_type != "run-out":
            raise ValueError("Invalid wicket on a no-ball")
        return self

    @property
    def is_legal(self):
        return self.extra_type not in ("wide", "noball")


class Predict(BaseModel):
    innings: int = Field(ge=1, le=2)
    over: int = Field(ge=0, lt=50)
    bucket: Bucket


class ChatInput(BaseModel):
    text: str = Field(min_length=1, max_length=500)

    @field_validator("text")
    @classmethod
    def clean_text(cls, value):
        if not value.strip():
            raise ValueError("Message cannot be blank")
        return value.strip()


class AskInput(BaseModel):
    question: str = Field(min_length=1, max_length=300)
