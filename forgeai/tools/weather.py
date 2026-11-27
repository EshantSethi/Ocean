"""Weather forecast from Open-Meteo (free, no API key)."""

from __future__ import annotations

import httpx
from pydantic import BaseModel, Field

from .registry import Tool, ToolContext, ToolError, register

GEOCODE_URL = "https://geocoding-api.open-meteo.com/v1/search"
FORECAST_URL = "https://api.open-meteo.com/v1/forecast"


class WeatherInput(BaseModel):
    location: str = Field(..., min_length=2, max_length=80, description="City or port name, e.g. 'Rotterdam'")
    days: int = Field(3, ge=1, le=7)


def _get(ctx: ToolContext, url: str, params: dict) -> dict:
    client = ctx.http_client or httpx
    try:
        resp = client.get(url, params=params, timeout=15)
        resp.raise_for_status()
        return resp.json()
    except httpx.HTTPError as exc:
        raise ToolError(f"weather service unavailable: {exc}") from exc


def _run(args: WeatherInput, ctx: ToolContext) -> str:
    geo = _get(ctx, GEOCODE_URL, {"name": args.location, "count": 1})
    if not geo.get("results"):
        raise ToolError(f"location not found: {args.location}")
    place = geo["results"][0]
    data = _get(ctx, FORECAST_URL, {
        "latitude": place["latitude"], "longitude": place["longitude"], "forecast_days": args.days,
        "daily": "temperature_2m_max,temperature_2m_min,precipitation_sum,wind_speed_10m_max",
        "timezone": "auto",
    })
    daily = data.get("daily") or {}
    lines = [f"Forecast for {place['name']}, {place.get('country', '')} (source: Open-Meteo):"]
    for i, day in enumerate(daily.get("time", [])):
        lines.append(
            f"{day}: {daily['temperature_2m_min'][i]}-{daily['temperature_2m_max'][i]} °C, "
            f"precipitation {daily['precipitation_sum'][i]} mm, max wind {daily['wind_speed_10m_max'][i]} km/h"
        )
    return "\n".join(lines)


register(Tool(
    name="weather",
    description="Gets a daily weather forecast (temperature, rain, wind) for a named location, up to 7 days.",
    input_model=WeatherInput,
    func=_run,
    use_when="users need current or forecast weather conditions at a place (e.g. a port, site or route)",
    capability_terms=("weather", "forecast"),
    trigger_terms=("weather", "forecast", "wind", "rain", "storm", "temperature", "sea state", "conditions at"),
))
