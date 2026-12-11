"""Runs a manual search inside Home Assistant.

The rules live in manuals.py. This module supplies the two things they need
from the outside world: the AI call and the network.
"""
from __future__ import annotations

import asyncio
import logging
import socket
from typing import Any

import aiohttp

from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.util import dt as dt_util

from . import attachments, manuals

_LOGGER = logging.getLogger(__name__)

AI_DOMAIN = "ai_task"
FETCH_TIMEOUT = aiohttp.ClientTimeout(total=20)
USER_AGENT = "HomeAssistant-DeviceAtlas"


def ai_available(hass: HomeAssistant) -> bool:
    """True when Home Assistant has an AI provider that can run a task."""
    return hass.services.has_service(AI_DOMAIN, "generate_data") and bool(hass.states.async_entity_ids(AI_DOMAIN))


async def _resolve(hass: HomeAssistant, host: str) -> list[str]:
    try:
        infos = await hass.loop.getaddrinfo(host, None, type=socket.SOCK_STREAM)
    except OSError:
        return []
    return sorted({info[4][0] for info in infos})


async def _fetch(hass: HomeAssistant, url: str) -> tuple[int, dict[str, str], bytes]:
    """One request, no redirects followed, at most READ_LIMIT bytes read."""
    session = async_get_clientsession(hass)
    try:
        async with session.get(url, allow_redirects=False, timeout=FETCH_TIMEOUT, headers={"User-Agent": USER_AGENT}) as response:
            body = b""
            if response.status == 200:
                while len(body) < manuals.READ_LIMIT:
                    chunk = await response.content.read(min(65536, manuals.READ_LIMIT - len(body)))
                    if not chunk:
                        break
                    body += chunk
            headers = {name.lower(): value for name, value in response.headers.items()}
            return response.status, headers, body
    except (aiohttp.ClientError, asyncio.TimeoutError) as err:
        raise ValueError(f"The site could not be reached ({type(err).__name__})") from err


async def async_find_manual(hass: HomeAssistant, manager: Any, device_id: str) -> dict[str, Any]:
    """Search for one device's manual. Returns {"status", "message", "url"?}.

    Never raises for an ordinary failure: the panel shows the message.
    """
    record = next((r for r in manager.records if r["id"] == device_id), None)
    if record is None:
        return {"status": manuals.ERROR, "message": "Unknown device"}

    key = manuals.cache_key(record["manufacturer"], record["model"])
    if key is None:
        return {"status": manuals.SKIPPED, "message": "The model is too vague to search for"}

    now = dt_util.utcnow()
    cache = manager.attached.setdefault("manual_cache", {})
    known = manuals.cache_get(cache, key, now)
    if known is not None:
        if known["url"]:
            try:
                manager.async_add_link(device_id, known["url"], "Manual", "ai")
            except ValueError as err:
                return {"status": manuals.ERROR, "message": str(err)}
            return {"status": manuals.CACHED, "message": "Found earlier for the same model", "url": known["url"]}
        return {"status": manuals.NOT_FOUND, "message": "Nothing was found for this model in the last month"}

    if not ai_available(hass):
        return {"status": manuals.ERROR, "message": "No AI provider is set up in Home Assistant"}

    try:
        answer = await hass.services.async_call(
            AI_DOMAIN,
            "generate_data",
            {
                "task_name": manuals.TASK_NAME,
                "instructions": manuals.build_instructions(record["manufacturer"], record["model"]),
                "structure": manuals.STRUCTURE,
            },
            blocking=True,
            return_response=True,
        )
    except HomeAssistantError as err:
        # Quota, rate limit, provider down. Not cached, so it can be tried again.
        return {"status": manuals.ERROR, "message": f"The AI provider reported: {err}"}

    url = manuals.parse_answer((answer or {}).get("data"))
    if url is None:
        manuals.cache_put(cache, key, None, None, now)
        manager.attached_changed()
        return {"status": manuals.NOT_FOUND, "message": "The AI did not know a manual for this model"}

    try:
        final, kind = await manuals.verify_url(
            url, record["model"], lambda u: _fetch(hass, u), lambda h: _resolve(hass, h)
        )
    except ValueError as err:
        manuals.cache_put(cache, key, None, None, now)
        manager.attached_changed()
        return {"status": manuals.NOT_FOUND, "message": f"The AI suggested an address that did not check out: {err}"}

    manuals.cache_put(cache, key, final, kind, now)
    manager.attached_changed()
    try:
        manager.async_add_link(device_id, final, "Manual", "ai")
    except ValueError as err:
        return {"status": manuals.ERROR, "message": str(err)}
    return {"status": manuals.FOUND, "message": "Found and checked", "url": final}
