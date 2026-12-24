"""LAN request and neighbour identity helpers."""

import errno
import ipaddress
import re
import socket
import subprocess


def client_ip(remote_addr: str | None) -> str:
    return remote_addr or "unknown"


def is_lan_address(value: str) -> bool:
    try:
        address = ipaddress.ip_address(value)
        return address.is_private or address.is_loopback or address.is_link_local
    except ValueError:
        return False


def normalized_ip(value: str | None) -> str:
    """Normalize IPv4-mapped IPv6 and scoped addresses for identity checks."""
    text = (value or "").split("%", 1)[0]
    try:
        address = ipaddress.ip_address(text)
        if isinstance(address, ipaddress.IPv6Address) and address.ipv4_mapped:
            return str(address.ipv4_mapped)
        return str(address)
    except ValueError:
        return text


def host_addresses() -> set[str]:
    """Discover addresses assigned to this server without trusting the client."""
    addresses = {"127.0.0.1", "::1"}
    try:
        for result in socket.getaddrinfo(socket.gethostname(), None):
            addresses.add(normalized_ip(result[4][0]))
    except OSError:
        pass
    for target in (("8.8.8.8", 80), ("1.1.1.1", 80)):
        probe = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            probe.connect(target)
            addresses.add(normalized_ip(probe.getsockname()[0]))
        except OSError:
            pass
        finally:
            probe.close()
    return addresses


def is_host_address(value: str | None, known_addresses: set[str] | None = None) -> bool:
    return normalized_ip(value) in (known_addresses if known_addresses is not None else host_addresses())


def resolve_mac(ip: str) -> str | None:
    """Best-effort ARP lookup; only works for neighbours visible to the host."""
    if not is_lan_address(ip):
        return None
    try:
        result = subprocess.run(["arp", "-a", ip], capture_output=True, text=True, timeout=1, check=False)
    except (OSError, subprocess.SubprocessError):
        return None
    match = re.search(r"(?:[0-9a-f]{2}[:-]){5}[0-9a-f]{2}", result.stdout, re.IGNORECASE)
    return match.group(0).replace("-", ":").lower() if match else None


def available_port(host: str, port: int) -> int:
    """Find an unused port before starting database and background workers."""
    family = socket.AF_INET6 if ":" in host else socket.AF_INET
    _, kind, _, _, address = socket.getaddrinfo(host, port, family, socket.SOCK_STREAM)[0]
    for candidate in range(port, 65536):
        with socket.socket(family, kind) as probe:
            if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
                probe.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
            else:
                probe.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                probe.bind((address[0], candidate, *address[2:]))
                probe.listen()
                return candidate
            except OSError as error:
                if error.errno != errno.EADDRINUSE:
                    raise
    raise OSError("No higher port available. Choose a different --port.")
