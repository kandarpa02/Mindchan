from __future__ import annotations

import asyncio
import ipaddress
import socket
from pathlib import Path
from urllib.request import url2pathname
from urllib.parse import urlsplit


# async def validate_public_url(url: str) -> str:
#     """Allow public HTTP(S) URLs only; reject local/private network targets."""
#     try:
#         parsed = urlsplit(url)
#         scheme = parsed.scheme.lower()
#         host = parsed.hostname
#         port = parsed.port
#     except ValueError as exc:
#         raise ValueError(f"Invalid URL: {exc}") from exc

#     if scheme not in {"http", "https"}:
#         raise ValueError("Only http:// and https:// URLs are supported")
#     if not host or parsed.username or parsed.password:
#         raise ValueError("URL must have a hostname and must not contain credentials")

#     normalized_host = host.rstrip(".").lower()
#     if normalized_host in {"localhost", "localhost.localdomain"} or normalized_host.endswith((".local", ".internal", ".test")):
#         raise PermissionError("Requests to local or internal hostnames are blocked")

#     try:
#         addresses = [ipaddress.ip_address(normalized_host)]
#     except ValueError:
#         try:
#             records = await asyncio.to_thread(
#                 socket.getaddrinfo,
#                 normalized_host,
#                 port or (443 if scheme == "https" else 80),
#                 type=socket.SOCK_STREAM,
#             )
#         except OSError as exc:
#             raise ValueError(f"Could not resolve hostname: {normalized_host}") from exc
#         addresses = [ipaddress.ip_address(record[4][0]) for record in records]

#     return url

async def validate_public_url(url: str) -> str:
    """Allow HTTP(S) URLs, including localhost and private network addresses."""
    try:
        parsed = urlsplit(url)
        scheme = parsed.scheme.lower()
        host = parsed.hostname
        port = parsed.port
    except ValueError as exc:
        raise ValueError(f"Invalid URL: {exc}") from exc

    if scheme not in {"http", "https"}:
        raise ValueError("Only http:// and https:// URLs are supported")

    if not host or parsed.username or parsed.password:
        raise ValueError("URL must have a hostname and must not contain credentials")

    return url


async def validate_browser_url(url: str, workspace: Path) -> str:
    """Allow public HTTP(S) pages and files contained in the workspace."""
    try:
        parsed = urlsplit(url)
    except ValueError as exc:
        raise ValueError(f"Invalid URL: {exc}") from exc

    if parsed.scheme.lower() != "file":
        return await validate_public_url(url)

    if parsed.netloc:
        raise ValueError("File URLs must not specify a host")

    try:
        path = Path(url2pathname(parsed.path)).resolve(strict=True)
    except (OSError, ValueError) as exc:
        raise ValueError("File URL must point to an existing workspace file") from exc

    root = workspace.resolve()
    from ...workspace.paths import assert_not_protected, database_root
    assert_not_protected(path, database_root(workspace))
    if not path.is_file():
        raise ValueError("File URL must point to a file")
    try:
        path.relative_to(root)
    except ValueError as exc:
        raise PermissionError("Browser file access is limited to the Mindchan workspace") from exc

    return url
