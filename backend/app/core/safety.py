"""Basic SSRF protection: the backend fetches URLs people type, so refuse anything that points at this
computer or a private network (routers, Docker internals, cloud metadata)."""
from __future__ import annotations

import asyncio
import ipaddress
import socket
from urllib.parse import urlsplit


class UnsafeURL(ValueError):
    pass


def check_url_shape(url: str) -> str:
    """Returns the cleaned URL or raises UnsafeURL with a plain-English reason."""
    url = (url or "").strip()
    parts = urlsplit(url)
    if parts.scheme not in ("http", "https"):
        raise UnsafeURL("The address must start with http:// or https://.")
    if not parts.hostname:
        raise UnsafeURL("That address has no website name in it.")
    if parts.username or parts.password:
        raise UnsafeURL("Addresses with a login in them are not allowed.")
    if len(url) > 2048:
        raise UnsafeURL("That address is too long.")
    return url


def _blocked(ip: ipaddress._BaseAddress) -> bool:
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped:
        ip = ip.ipv4_mapped
    return (ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_multicast or ip.is_reserved
            or ip.is_unspecified or (isinstance(ip, ipaddress.IPv4Address) and ip in ipaddress.ip_network("100.64.0.0/10")))


async def check_url_target(url: str, allow_private: bool = False) -> None:
    """Resolve the host and refuse private, loopback, link-local and other internal addresses."""
    host = urlsplit(url).hostname or ""
    if allow_private:
        return
    if host.lower() in ("localhost",) or host.lower().endswith((".local", ".internal", ".localhost")):
        raise UnsafeURL("Addresses on this computer or your private network can't be audited.")
    try:
        literal = ipaddress.ip_address(host.strip("[]"))
    except ValueError:
        literal = None
    if literal is not None:
        if _blocked(literal):
            raise UnsafeURL("Addresses on this computer or your private network can't be audited.")
        return
    loop = asyncio.get_running_loop()
    try:
        infos = await loop.getaddrinfo(host, None, type=socket.SOCK_STREAM)
    except socket.gaierror:
        # The fetch itself reports "site not found"; a proxy may also resolve names for us.
        return
    for info in infos:
        try:
            ip = ipaddress.ip_address(info[4][0].split("%")[0])
        except ValueError:
            continue
        if _blocked(ip):
            raise UnsafeURL("Addresses on this computer or your private network can't be audited.")
