"""Model definitions."""
from pydantic import BaseModel, Field


# A register entry is a [register_id, value] pair
WinetParam = list[int]


class WinetGetRegisterResult(BaseModel):
    """Base model for Winet stove status data."""

    params: list[WinetParam] = Field(default=[])
    cat: int = Field(default=0)
    signal: int = Field(default=0)
    bk: int = Field(default=0)
    authLevel: int = Field(default=0)
    model: int = Field(default=0)
    name: str = Field(default="unset")
