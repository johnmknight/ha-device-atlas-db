"""HTTP endpoints for the files attached to a device.

Upload:   POST /api/device_atlas/upload/{device_id}   multipart, admin only
Download: GET  /api/device_atlas/file/{file_id}       any signed-in user

Both need a signed-in user. The panel shows photos with <img> tags, which
cannot send a login header, so it asks for signed addresses that expire
(see the device_atlas/files WebSocket command).
"""
from __future__ import annotations

import logging
from urllib.parse import quote

from aiohttp import web

from homeassistant.components.http import KEY_HASS, HomeAssistantView

from .attachments import MAX_DOC_BYTES, content_type
from .const import DOMAIN

_LOGGER = logging.getLogger(__name__)

UPLOAD_URL = f"/api/{DOMAIN}/upload/{{device_id}}"
FILE_URL = f"/api/{DOMAIN}/file/{{file_id}}"
CHUNK = 64 * 1024


def file_path_for(file_id: str) -> str:
    """The address of one stored file, before signing."""
    return f"/api/{DOMAIN}/file/{file_id}"


def _manager(request: web.Request):
    return request.app[KEY_HASS].data.get(DOMAIN, {}).get("manager")


class UploadView(HomeAssistantView):
    """Take one or more files for a device."""

    url = UPLOAD_URL
    name = f"api:{DOMAIN}:upload"
    requires_auth = True

    async def post(self, request: web.Request, device_id: str) -> web.Response:
        user = request.get("hass_user")
        if user is None or not user.is_admin:
            return self.json_message("Only an administrator can add files", 403)
        manager = _manager(request)
        if manager is None:
            return self.json_message("Device Atlas is not set up", 503)

        try:
            reader = await request.multipart()
        except (AssertionError, ValueError):
            return self.json_message("Expected a file upload", 400)

        added = []
        while True:
            part = await reader.next()
            if part is None:
                break
            if not part.filename:
                continue
            # Read in pieces and stop as soon as the limit is passed, so an
            # oversized upload is never held in memory whole.
            chunks: list[bytes] = []
            size = 0
            while True:
                chunk = await part.read_chunk(CHUNK)
                if not chunk:
                    break
                size += len(chunk)
                if size > MAX_DOC_BYTES:
                    return self.json_message(f"The file is too large (limit {MAX_DOC_BYTES // (1024 * 1024)} MB)", 413)
                chunks.append(chunk)
            try:
                added.append(await manager.async_add_file(device_id, part.filename, b"".join(chunks)))
            except ValueError as err:
                return self.json_message(str(err), 400)

        if not added:
            return self.json_message("No file was sent", 400)
        return self.json({"added": added})


class FileView(HomeAssistantView):
    """Send one stored file to a signed-in user."""

    url = FILE_URL
    name = f"api:{DOMAIN}:file"
    requires_auth = True

    async def get(self, request: web.Request, file_id: str) -> web.StreamResponse:
        manager = _manager(request)
        found = manager.find_file(file_id) if manager else None
        if not found:
            return web.Response(status=404)
        record, path = found
        if not await request.app[KEY_HASS].async_add_executor_job(path.is_file):
            return web.Response(status=404)

        mime, inline = content_type(record)
        disposition = "inline" if inline else "attachment"
        return web.FileResponse(
            path,
            headers={
                "Content-Type": mime,
                "Content-Disposition": f"{disposition}; filename*=UTF-8''{quote(record['name'])}",
                # Never let the browser guess a type or run anything from an upload.
                "X-Content-Type-Options": "nosniff",
                "Content-Security-Policy": "sandbox; default-src 'none'; style-src 'unsafe-inline'; img-src 'self' data:",
                "Cache-Control": "private, max-age=3600",
            },
        )
