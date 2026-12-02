"""Explicit opt-in for one network address; the default remains local-only."""
import os
from ipaddress import IPv4Address


def shared_address():
    value = os.environ.get("RESUMEFIT_SHARE_IP", "")
    if not value:
        return None
    address = IPv4Address(value)
    if address.is_unspecified or address.is_multicast or address.is_loopback:
        raise ValueError("Specify the IPv4 address of the Radmin VPN adapter")
    port = int(os.environ.get("RESUMEFIT_SHARE_PORT", "8000"))
    if not 1 <= port <= 65535:
        raise ValueError("Invalid sharing port")
    return str(address), port


def allowed_request(host, origin):
    hosts = {"localhost", "127.0.0.1", "testserver"}
    origins = {"http://127.0.0.1:8000", "http://localhost:8000", "http://127.0.0.1:5173", "http://localhost:5173"}
    shared = shared_address()
    if shared:
        ip, port = shared
        hosts.add(ip)
        origins.add(f"http://{ip}:{port}")
    hostname = host.split(":")[0]
    return hostname in hosts and (not origin or origin in origins)
