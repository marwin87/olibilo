from pydantic import BaseModel, Field, field_validator


class SmtpBase(BaseModel):
    host: str = Field("", max_length=255)
    port: int = Field(default=587, ge=1, le=65535)
    user: str = Field("", max_length=255)
    use_tls: bool = True
    from_addr: str = Field("", max_length=255)

    @field_validator("host", "user", "from_addr")
    @classmethod
    def trimmed(cls, v: str) -> str:
        return v.strip()


class SmtpIn(SmtpBase):
    password: str | None = Field(None, max_length=256)


class SmtpOut(SmtpBase):
    has_password: bool
