"""External Disaster Information Source Connectors (NDMA SACHET, NASA EONET).

Each connector queries only official documented endpoints, handles timeouts/SSL/auth
failures gracefully without crashing, and never invents disaster events or coordinates.
"""

from dataclasses import dataclass, field
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from html.parser import HTMLParser
import re
from typing import Any, Dict, List, Optional, Tuple
import xml.etree.ElementTree as ET
import certifi
import httpx

from app.core.config import settings

# Operational bounding box for India (lat 6°N–38°N, lon 68°E–99°E)
INDIA_LAT_MIN, INDIA_LAT_MAX = 6.0, 38.0
INDIA_LON_MIN, INDIA_LON_MAX = 68.0, 99.0


@dataclass
class ParsedExternalEvent:
    """Normalized event parsed from an external disaster feed."""

    external_source_id: str
    source_name: str
    source_reference_url: Optional[str]
    disaster_type: str
    event_title: str
    description: Optional[str] = None
    state: Optional[str] = None
    district: Optional[str] = None
    locality: Optional[str] = None
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    severity: Optional[str] = None
    event_status: str = "Active"
    verification_status: str = "Satellite or Event Detection"
    geographic_confidence: str = "Unverified / Missing"
    reported_at: Optional[datetime] = None
    raw_payload: Dict[str, Any] = field(default_factory=dict)


@dataclass
class ConnectorResult:
    """Outcome of querying a single external disaster source."""

    source_name: str
    endpoint_url: str
    requires_credentials: bool
    credentials_configured: bool
    status: str  # connected, unavailable, unconfigured, error
    events: List[ParsedExternalEvent] = field(default_factory=list)
    error_message: Optional[str] = None


def _is_within_india(lat: Optional[float], lon: Optional[float]) -> bool:
    if lat is None or lon is None:
        return False
    return INDIA_LAT_MIN <= lat <= INDIA_LAT_MAX and INDIA_LON_MIN <= lon <= INDIA_LON_MAX


def _normalize_disaster_type(raw_text: str) -> str:
    text = (raw_text or "").lower()
    if "flash flood" in text:
        return "Flash Flood"
    if "flood" in text or "inundation" in text:
        return "Flood"
    if "cyclone" in text or "storm" in text or "typhoon" in text or "depression" in text:
        return "Cyclone"
    if "landslide" in text or "mudslide" in text:
        return "Landslide"
    if "heavy rain" in text or "rainfall" in text or "thunderstorm" in text:
        return "Heavy Rainfall"
    if "earthquake" in text or "seismic" in text:
        return "Earthquake"
    if "heatwave" in text or "heat wave" in text:
        return "Heatwave"
    return "Other"


def _normalize_severity(raw_sev: Optional[str]) -> Optional[str]:
    if not raw_sev:
        return None
    val = raw_sev.strip().lower()
    if val in ("extreme", "critical", "red"):
        return "Critical"
    if val in ("severe", "high", "orange"):
        return "High"
    if val in ("moderate", "medium", "yellow"):
        return "Moderate"
    if val in ("minor", "low", "green"):
        return "Low"
    return None


def _parse_datetime(raw_dt: Optional[str]) -> Optional[datetime]:
    if not raw_dt:
        return None
    try:
        iso_dt = datetime.fromisoformat(raw_dt.replace("Z", "+00:00"))
        return iso_dt if iso_dt.tzinfo else iso_dt.replace(tzinfo=timezone.utc)
    except ValueError:
        pass
    try:
        parsed = parsedate_to_datetime(raw_dt)
        return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)
    except (TypeError, ValueError):
        return None


def _extract_state_from_text(text: Optional[str]) -> Optional[str]:
    if not text:
        return None
    indian_states = [
        "Andhra Pradesh", "Arunachal Pradesh", "Assam", "Bihar", "Chhattisgarh",
        "Goa", "Gujarat", "Haryana", "Himachal Pradesh", "Jharkhand", "Karnataka",
        "Kerala", "Madhya Pradesh", "Maharashtra", "Manipur", "Meghalaya", "Mizoram",
        "Nagaland", "Odisha", "Punjab", "Rajasthan", "Sikkim", "Tamil Nadu",
        "Telangana", "Tripura", "Uttar Pradesh", "Uttarakhand", "West Bengal",
        "Delhi", "Jammu and Kashmir", "Ladakh", "Puducherry", "Andaman and Nicobar",
    ]
    lower = text.lower()
    for st in indian_states:
        if st.lower() in lower:
            return st
    return None


class _SachetIndexHTMLParser(HTMLParser):
    """Extracts CAP FetchXMLFile alert links, titles, and timestamps from NDMA SACHET's XSLT HTML index."""

    def __init__(self) -> None:
        super().__init__()
        self.entries: List[Dict[str, Optional[str]]] = []
        self._current_href: Optional[str] = None
        self._current_title_parts: List[str] = []
        self._in_link = False
        self._in_comments_span = False
        self._comment_parts: List[str] = []

    def handle_starttag(self, tag: str, attrs: List[Tuple[str, Optional[str]]]) -> None:
        attr_dict = dict(attrs)
        if tag.lower() == "a":
            href = (attr_dict.get("href") or "").strip()
            if "FetchXMLFile" in href and "identifier=" in href:
                self._current_href = href
                self._current_title_parts = []
                self._in_link = True
        elif tag.lower() == "span" and "comments" in (attr_dict.get("class") or ""):
            self._in_comments_span = True
            self._comment_parts = []

    def handle_data(self, data: str) -> None:
        if self._in_link:
            self._current_title_parts.append(data)
        elif self._in_comments_span:
            self._comment_parts.append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag.lower() == "a" and self._in_link:
            title = " ".join("".join(self._current_title_parts).split()).strip()
            if self._current_href and title:
                self.entries.append(
                    {"href": self._current_href, "title": title, "pub_date": None}
                )
            self._in_link = False
            self._current_href = None
            self._current_title_parts = []
        elif tag.lower() == "span" and self._in_comments_span:
            dt_text = " ".join("".join(self._comment_parts).split()).strip()
            if dt_text and self.entries and self.entries[-1]["pub_date"] is None:
                self.entries[-1]["pub_date"] = dt_text
            self._in_comments_span = False
            self._comment_parts = []


class NdmaSachetConnector:
    """Connector for NDMA SACHET official CAP/RSS disaster alert feed."""

    source_name = "NDMA SACHET"

    def fetch(self) -> ConnectorResult:
        url = settings.NDMA_SACHET_RSS_URL
        verify: Any = settings.NDMA_SACHET_CA_BUNDLE or certifi.where()
        try:
            with httpx.Client(timeout=settings.EXTERNAL_API_TIMEOUT_SECONDS, verify=verify) as client:
                resp = client.get(url, follow_redirects=True)
                resp.raise_for_status()
                events = self.parse_response(
                    resp.text,
                    content_type=resp.headers.get("content-type", ""),
                    source_url=url,
                    http_client=client,
                )
            return ConnectorResult(
                source_name=self.source_name,
                endpoint_url=url,
                requires_credentials=False,
                credentials_configured=True,
                status="connected",
                events=events,
            )
        except httpx.TimeoutException as exc:
            return ConnectorResult(
                source_name=self.source_name,
                endpoint_url=url,
                requires_credentials=False,
                credentials_configured=True,
                status="unavailable",
                error_message=f"NDMA SACHET request timed out: {exc}",
            )
        except httpx.HTTPStatusError as exc:
            code = exc.response.status_code if exc.response is not None else "HTTP"
            return ConnectorResult(
                source_name=self.source_name,
                endpoint_url=url,
                requires_credentials=False,
                credentials_configured=True,
                status="unavailable",
                error_message=f"NDMA SACHET HTTP error ({code}): {exc}",
            )
        except httpx.HTTPError as exc:
            msg = f"NDMA SACHET connection error: {exc}"
            if "CERTIFICATE_VERIFY_FAILED" in str(exc) or "SSL" in str(exc):
                msg = (
                    "NDMA SACHET SSL certificate verification failed (missing local/institutional CA issuer). "
                    "Strict TLS verification is enforced; configure NDMA_SACHET_CA_BUNDLE if an institutional CA bundle is required."
                )
            return ConnectorResult(
                source_name=self.source_name,
                endpoint_url=url,
                requires_credentials=False,
                credentials_configured=True,
                status="unavailable",
                error_message=msg,
            )
        except (ET.ParseError, ValueError) as exc:
            return ConnectorResult(
                source_name=self.source_name,
                endpoint_url=url,
                requires_credentials=False,
                credentials_configured=True,
                status="error",
                error_message=f"NDMA SACHET feed parse error: {exc}",
            )

    def parse_response(
        self,
        body_text: str,
        content_type: str = "",
        source_url: Optional[str] = None,
        http_client: Optional[httpx.Client] = None,
    ) -> List[ParsedExternalEvent]:
        """Dispatch NDMA SACHET response safely between RSS XML, CAP 1.2 XML, and SACHET HTML feed index."""
        stripped = (body_text or "").lstrip()
        head = stripped[:500].lower()
        ct_lower = (content_type or "").lower()

        if not stripped:
            raise ValueError("Empty response body received from NDMA SACHET")

        # 1. Direct CAP 1.2 XML alert document
        if "<cap:alert" in head or "<alert " in head or head.startswith("<alert>"):
            cap_evt = self.parse_cap_xml(stripped, source_url=source_url)
            return [cap_evt] if cap_evt else []

        # 2. Standard RSS / Atom XML feed
        if "<rss" in head or "<feed" in head or (
            ("xml" in ct_lower) and "<html" not in head and "<!doctype html" not in head
        ):
            return self.parse_rss_xml(stripped, source_url=source_url)

        # 3. NDMA SACHET XSLT-rendered HTML CAP feed index (reject generic HTML error pages)
        if "text/html" in ct_lower or "<html" in head or "<!doctype" in head:
            index_entries = self.parse_sachet_html_index(stripped)
            events: List[ParsedExternalEvent] = []
            for entry in index_entries[:25]:
                href = entry["href"] or ""
                title = entry["title"] or ""
                pub_dt = _parse_datetime(entry.get("pub_date"))
                id_match = re.search(r"identifier=([^&]+)", href)
                ext_id = id_match.group(1) if id_match else href

                cap_evt: Optional[ParsedExternalEvent] = None
                if http_client is not None and href:
                    try:
                        cap_resp = http_client.get(href, follow_redirects=True)
                        if cap_resp.status_code == 200:
                            cap_evt = self.parse_cap_xml(cap_resp.text, source_url=href)
                    except (httpx.HTTPError, ET.ParseError, ValueError):
                        cap_evt = None

                if cap_evt is not None:
                    if not cap_evt.reported_at and pub_dt:
                        cap_evt.reported_at = pub_dt
                    events.append(cap_evt)
                elif title:
                    state = _extract_state_from_text(title)
                    events.append(
                        ParsedExternalEvent(
                            external_source_id=str(ext_id)[:200],
                            source_name=self.source_name,
                            source_reference_url=href or source_url,
                            disaster_type=_normalize_disaster_type(title),
                            event_title=title[:300],
                            description=None,
                            state=state,
                            severity=None,
                            event_status="Active",
                            verification_status="Official Government Warning",
                            geographic_confidence="District/State Approximate" if state else "Unverified / Missing",
                            reported_at=pub_dt,
                            raw_payload={"index_href": href, "title": title, "pub_date": entry.get("pub_date")},
                        )
                    )
            return events

        raise ValueError("Unsupported non-XML/non-feed response format from NDMA SACHET")

    def parse_sachet_html_index(self, html_text: str) -> List[Dict[str, Optional[str]]]:
        """Parse NDMA SACHET's HTML-rendered CAP index; reject HTML error pages lacking CAP links."""
        parser = _SachetIndexHTMLParser()
        parser.feed(html_text)
        if not parser.entries:
            raise ValueError(
                "NDMA SACHET returned an HTML page without valid CAP FetchXMLFile alert links (possible portal error or maintenance page)."
            )
        return parser.entries

    def parse_cap_xml(self, xml_text: str, source_url: Optional[str] = None) -> Optional[ParsedExternalEvent]:
        """Parse an individual CAP 1.2 XML alert (<cap:alert>) supporting XML namespaces and optional fields."""
        root = ET.fromstring(xml_text)

        def _find_text(parent: ET.Element, local_name: str) -> Optional[str]:
            target = local_name.lower()
            for el in parent.iter():
                if el.tag.split("}")[-1].lower() == target and el.text:
                    val = el.text.strip()
                    if val:
                        return val
            return None

        identifier = _find_text(root, "identifier") or source_url
        sender = _find_text(root, "sender")
        sent_dt = _parse_datetime(_find_text(root, "sent") or _find_text(root, "effective"))
        msg_type = (_find_text(root, "msgType") or "").lower()
        cap_event = _find_text(root, "event")
        headline = _find_text(root, "headline")
        description = _find_text(root, "description")
        severity_raw = _find_text(root, "severity")
        area_desc = _find_text(root, "areaDesc")
        polygon_raw = _find_text(root, "polygon") or _find_text(root, "circle")

        title = headline or cap_event or ""
        if not title or not identifier:
            return None

        lat_val: Optional[float] = None
        lon_val: Optional[float] = None
        if polygon_raw:
            match = re.search(r"(-?\d+\.\d+)\s*,\s*(-?\d+\.\d+)", polygon_raw)
            if match:
                cand_lat, cand_lon = float(match.group(1)), float(match.group(2))
                if _is_within_india(cand_lat, cand_lon):
                    lat_val, lon_val = cand_lat, cand_lon

        combined_text = f"{cap_event or ''} {title} {description or ''} {area_desc or ''} {sender or ''}"
        state = _extract_state_from_text(combined_text)
        if not state and sender:
            state = _extract_state_from_text(sender.replace("-", " "))

        geo_conf = (
            "Exact Coordinates"
            if lat_val is not None and lon_val is not None
            else ("District/State Approximate" if state or area_desc else "Unverified / Missing")
        )
        status_val = "Cancelled" if msg_type == "cancel" else "Active"

        return ParsedExternalEvent(
            external_source_id=str(identifier)[:200],
            source_name=self.source_name,
            source_reference_url=source_url,
            disaster_type=_normalize_disaster_type(combined_text),
            event_title=title[:300],
            description=description,
            state=state,
            district=area_desc[:100] if area_desc else None,
            latitude=lat_val,
            longitude=lon_val,
            severity=_normalize_severity(severity_raw),
            event_status=status_val,
            verification_status="Official Government Warning",
            geographic_confidence=geo_conf,
            reported_at=sent_dt,
            raw_payload={
                "identifier": identifier,
                "sender": sender,
                "event": cap_event,
                "headline": headline,
                "areaDesc": area_desc,
                "severity": severity_raw,
                "msgType": msg_type,
            },
        )

    def parse_rss_xml(self, xml_text: str, source_url: Optional[str] = None) -> List[ParsedExternalEvent]:
        """Parse NDMA SACHET RSS/Atom XML into normalized official warning events, isolating malformed items."""
        root = ET.fromstring(xml_text)
        events: List[ParsedExternalEvent] = []

        # Support both RSS <item> and Atom <entry> regardless of XML namespace
        candidates = [
            el for el in root.iter()
            if el.tag.split("}")[-1].lower() in ("item", "entry")
        ]

        for item in candidates:
            try:
                title = ""
                link: Optional[str] = source_url
                guid = ""
                description: Optional[str] = None
                pub_date: Optional[datetime] = None
                severity_raw: Optional[str] = None
                area_desc: Optional[str] = None
                lat_val: Optional[float] = None
                lon_val: Optional[float] = None
                status_val = "Active"

                for child in item:
                    tag_lower = child.tag.split("}")[-1].lower()
                    text_val = (child.text or "").strip()
                    if tag_lower == "title" and text_val:
                        title = text_val
                    elif tag_lower == "link":
                        href = (child.attrib.get("href") or text_val).strip()
                        if href:
                            link = href
                    elif tag_lower in ("guid", "id", "identifier") and text_val:
                        guid = text_val
                    elif tag_lower in ("description", "summary", "content") and text_val:
                        description = text_val
                    elif tag_lower in ("pubdate", "published", "updated") and text_val:
                        pub_date = _parse_datetime(text_val)
                    elif tag_lower == "severity" and text_val:
                        severity_raw = text_val
                    elif tag_lower == "areadesc" and text_val:
                        area_desc = text_val
                    elif tag_lower == "msgtype" and text_val.lower() == "cancel":
                        status_val = "Cancelled"
                    elif tag_lower in ("polygon", "circle", "point") and text_val:
                        match = re.search(r"(-?\d+\.\d+)\s*,\s*(-?\d+\.\d+)", text_val)
                        if match:
                            cand_lat, cand_lon = float(match.group(1)), float(match.group(2))
                            if _is_within_india(cand_lat, cand_lon):
                                lat_val, lon_val = cand_lat, cand_lon

                if not title:
                    continue
                guid = (guid or link or title).strip()

                combined_text = f"{title} {description or ''} {area_desc or ''}"
                state = _extract_state_from_text(combined_text)
                geo_conf = (
                    "Exact Coordinates"
                    if lat_val is not None and lon_val is not None
                    else ("District/State Approximate" if state or area_desc else "Unverified / Missing")
                )

                events.append(
                    ParsedExternalEvent(
                        external_source_id=guid[:200],
                        source_name=self.source_name,
                        source_reference_url=link,
                        disaster_type=_normalize_disaster_type(combined_text),
                        event_title=title[:300],
                        description=description,
                        state=state,
                        district=area_desc[:100] if area_desc else None,
                        latitude=lat_val,
                        longitude=lon_val,
                        severity=_normalize_severity(severity_raw),
                        event_status=status_val,
                        verification_status="Official Government Warning",
                        geographic_confidence=geo_conf,
                        reported_at=pub_date,
                        raw_payload={
                            "guid": guid,
                            "title": title,
                            "link": link,
                            "areaDesc": area_desc,
                            "severity": severity_raw,
                        },
                    )
                )
            except Exception:
                # Malformed individual entry must not crash the entire feed synchronization
                continue
        return events


class NasaEonetConnector:
    """Connector for NASA EONET v3 API (supplementary satellite/natural event detections)."""

    source_name = "NASA EONET"

    def fetch(self) -> ConnectorResult:
        url = settings.NASA_EONET_API_URL
        params = {"days": 30, "limit": 100}
        try:
            with httpx.Client(timeout=settings.EXTERNAL_API_TIMEOUT_SECONDS) as client:
                resp = client.get(url, params=params)
                resp.raise_for_status()
                payload = resp.json()
            events = self.parse_eonet_json(payload)
            return ConnectorResult(
                source_name=self.source_name,
                endpoint_url=url,
                requires_credentials=False,
                credentials_configured=True,
                status="connected",
                events=events,
            )
        except httpx.TimeoutException as exc:
            return ConnectorResult(
                source_name=self.source_name,
                endpoint_url=url,
                requires_credentials=False,
                credentials_configured=True,
                status="unavailable",
                error_message=f"NASA EONET request timed out: {exc}",
            )
        except httpx.HTTPError as exc:
            return ConnectorResult(
                source_name=self.source_name,
                endpoint_url=url,
                requires_credentials=False,
                credentials_configured=True,
                status="unavailable",
                error_message=f"NASA EONET connection error: {exc}",
            )
        except ValueError as exc:
            return ConnectorResult(
                source_name=self.source_name,
                endpoint_url=url,
                requires_credentials=False,
                credentials_configured=True,
                status="error",
                error_message=f"Invalid NASA EONET JSON response: {exc}",
            )

    def parse_eonet_json(self, payload: Dict[str, Any]) -> List[ParsedExternalEvent]:
        """Parse NASA EONET v3 JSON, keeping only events with coordinates inside India bounds."""
        raw_events = payload.get("events", [])
        if not isinstance(raw_events, list):
            return []

        parsed_events: List[ParsedExternalEvent] = []
        for item in raw_events:
            if not isinstance(item, dict):
                continue
            ext_id = str(item.get("id") or "").strip()
            title = str(item.get("title") or "").strip()
            if not ext_id or not title:
                continue

            geometries = item.get("geometry") or []
            lat_val: Optional[float] = None
            lon_val: Optional[float] = None
            latest_dt: Optional[datetime] = None

            # Use the latest geometry point if Point coordinates are within India
            for geom in reversed(geometries):
                coords = geom.get("coordinates") if isinstance(geom, dict) else None
                if isinstance(coords, list) and len(coords) >= 2 and isinstance(coords[0], (int, float)):
                    cand_lon, cand_lat = float(coords[0]), float(coords[1])
                    if _is_within_india(cand_lat, cand_lon):
                        lat_val, lon_val = cand_lat, cand_lon
                        latest_dt = _parse_datetime(geom.get("date"))
                        break

            # Only include India-region events
            if lat_val is None or lon_val is None:
                continue

            categories = item.get("categories") or []
            cat_titles = " ".join(
                str(c.get("title") or c.get("id") or "") for c in categories if isinstance(c, dict)
            )
            is_closed = bool(item.get("closed"))
            state = _extract_state_from_text(title)

            parsed_events.append(
                ParsedExternalEvent(
                    external_source_id=ext_id[:200],
                    source_name=self.source_name,
                    source_reference_url=item.get("link") or f"https://eonet.gsfc.nasa.gov/api/v3/events/{ext_id}",
                    disaster_type=_normalize_disaster_type(f"{cat_titles} {title}"),
                    event_title=title[:300],
                    description=item.get("description") or f"NASA EONET observed category: {cat_titles or 'Natural Event'}.",
                    state=state,
                    latitude=lat_val,
                    longitude=lon_val,
                    severity=None,  # NASA EONET does not supply official disaster severity
                    event_status="Closed" if is_closed else "Active",
                    verification_status="Satellite or Event Detection",
                    geographic_confidence="Exact Coordinates",
                    reported_at=latest_dt,
                    raw_payload=item,
                )
            )
        return parsed_events
