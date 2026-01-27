from pydantic import BaseModel, Field
from typing import Optional
from datetime import date as date_type

class GhanaFXData(BaseModel):
    """Model for Ghana FX data."""
    date: date_type = Field(description="The date of the rate.")
    rate: float = Field(description="The exchange rate (USD/GHS).")
    open: Optional[float] = Field(None, description="Opening rate.")
    high: Optional[float] = Field(None, description="Highest rate.")
    low: Optional[float] = Field(None, description="Lowest rate.")
    close: Optional[float] = Field(None, description="Closing rate.")
    volume: Optional[float] = Field(None, description="Trading volume.")
    currency_pair: str = Field(default="USD/GHS", description="The currency pair.")

class GhanaBondData(BaseModel):
    """Model for Ghana Bond data."""
    date: date_type = Field(description="The date of the yield.")
    tenor: str = Field(description="The bond tenor (e.g., 2 Year, 5 Year).")
    open: Optional[float] = Field(None, description="Opening yield.")
    high: Optional[float] = Field(None, description="Highest yield.")
    low: Optional[float] = Field(None, description="Lowest yield.")
    close: float = Field(description="Closing yield.")
    volume: float = Field(default=0.0, description="Trading volume.")
