from __future__ import annotations

import xml.etree.ElementTree as ET
from dataclasses import dataclass
from functools import lru_cache
from typing import Any
from urllib.parse import urljoin

import httpx


@dataclass(frozen=True)
class Tr064Service:
    service_type: str
    control_url: str


class FritzTr064Client:
    """
    Minimal TR-064 SOAP client for FRITZ!Box.

    - Discovers services from /tr64desc.xml
    - Uses HTTP Digest Auth (works for most FritzOS setups)
    """

    def __init__(
        self,
        base_url: str,
        username: str,
        password: str,
        timeout_s: float = 10.0,
        verify_tls: bool = True,
    ) -> None:
        self._base_url = base_url.rstrip("/") + "/"
        self._username = username
        self._password = password
        self._timeout_s = timeout_s
        self._verify_tls = verify_tls

    def _http(self) -> httpx.Client:
        return httpx.Client(
            timeout=self._timeout_s,
            verify=self._verify_tls,
            auth=httpx.DigestAuth(self._username, self._password),
        )

    @lru_cache(maxsize=1)
    def discover_services(self) -> dict[str, list[Tr064Service]]:
        """
        Returns service_type -> list[service] (multiple services may share the same type).
        """
        desc_url = urljoin(self._base_url, "tr64desc.xml")
        with self._http() as client:
            response = client.get(desc_url)
            response.raise_for_status()
        root = ET.fromstring(response.text)
        services: dict[str, list[Tr064Service]] = {}
        for elem in root.iter():
            if not elem.tag.endswith("service"):
                continue
            service_type = None
            control_url = None
            for child in list(elem):
                if child.tag.endswith("serviceType"):
                    service_type = (child.text or "").strip()
                elif child.tag.endswith("controlURL"):
                    control_url = (child.text or "").strip()
            if service_type and control_url:
                services.setdefault(service_type, []).append(
                    Tr064Service(service_type=service_type, control_url=control_url)
                )
        return services

    def _soap_body(self, service_type: str, action: str, args: dict[str, Any] | None) -> str:
        args = args or {}
        arg_xml = "".join(f"<{k}>{_xml_escape(str(v))}</{k}>" for k, v in args.items())
        return (
            '<?xml version="1.0" encoding="utf-8"?>'
            '<s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/" '
            's:encodingStyle="http://schemas.xmlsoap.org/soap/encoding/">'
            "<s:Body>"
            f'<u:{action} xmlns:u="{_xml_escape(service_type)}">'
            f"{arg_xml}"
            f"</u:{action}>"
            "</s:Body>"
            "</s:Envelope>"
        )

    def call(self, service_type: str, action: str, args: dict[str, Any] | None = None) -> dict[str, str]:
        services = self.discover_services()
        candidates = services.get(service_type)
        if not candidates:
            raise RuntimeError(f"TR-064 service not found: {service_type}")
        # Most service types are unique. If multiple exist, the first one is usually fine.
        service = candidates[0]
        url = urljoin(self._base_url, service.control_url.lstrip("/"))
        body = self._soap_body(service_type, action, args)
        headers = {
            "content-type": 'text/xml; charset="utf-8"',
            "soapaction": f'"{service_type}#{action}"',
        }
        with self._http() as client:
            response = client.post(url, content=body.encode("utf-8"), headers=headers)
            response.raise_for_status()
        return _parse_soap_response(response.text)


def _xml_escape(text: str) -> str:
    return (
        text.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
        .replace("'", "&apos;")
    )


def _parse_soap_response(xml_text: str) -> dict[str, str]:
    # Best-effort parse: return all leaf tags (local-name) -> text.
    root = ET.fromstring(xml_text)
    output: dict[str, str] = {}
    for elem in root.iter():
        if list(elem):
            continue
        tag = elem.tag.split("}", 1)[-1] if "}" in elem.tag else elem.tag
        if not tag or tag.lower() in {"envelope", "body"}:
            continue
        if elem.text is None:
            continue
        output[tag] = elem.text.strip()
    return output

