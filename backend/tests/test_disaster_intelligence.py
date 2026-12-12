"""Comprehensive tests for India-wide Disaster Intelligence & Automatic Notification System."""

import asyncio
from unittest.mock import patch

from app.models.warehouse import Warehouse
from app.models.village import AffectedVillage
from app.models.supply import ReliefSupply
from app.models.inventory import WarehouseInventory
from app.models.demand import VillageDemand
from app.models.transport_cost import TransportationCost
from app.models.alert import EmergencyAlert
from app.models.disaster_intelligence import DisasterEvent
from app.services.disaster_connectors import (
    ConnectorResult,
    ParsedExternalEvent,
    NdmaSachetConnector,
    NasaEonetConnector,
)
from app.services import disaster_intelligence_service
from app.services.disaster_scheduler import run_disaster_polling_loop


SAMPLE_NDMA_RSS = """<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0" xmlns:cap="urn:oasis:names:tc:emergency:cap:1.2">
  <channel>
    <title>NDMA SACHET CAP Feed</title>
    <item>
      <title>Severe Flood Warning for Majuli, Assam</title>
      <link>https://sachet.ndma.gov.in/alert/101</link>
      <guid>ndma-101</guid>
      <description>Brahmaputra water level rising above danger mark.</description>
      <pubDate>Thu, 11 Dec 2026 08:00:00 GMT</pubDate>
      <cap:severity>Extreme</cap:severity>
      <cap:areaDesc>Majuli</cap:areaDesc>
      <cap:polygon>26.95,94.16 26.96,94.17</cap:polygon>
    </item>
  </channel>
</rss>
"""

SAMPLE_EONET_JSON = {
    "events": [
        {
            "id": "EONET_IND_1",
            "title": "Flooding observed in Assam Basin",
            "link": "https://eonet.gsfc.nasa.gov/api/v3/events/EONET_IND_1",
            "categories": [{"id": "floods", "title": "Floods"}],
            "geometry": [{"date": "2026-12-11T07:00:00Z", "type": "Point", "coordinates": [94.16, 26.95]}],
        },
        {
            "id": "EONET_US_1",
            "title": "Wildfire in California",
            "categories": [{"id": "wildfires", "title": "Wildfires"}],
            "geometry": [{"date": "2026-12-11T07:00:00Z", "type": "Point", "coordinates": [-120.5, 37.2]}],
        },
    ]
}

class _StubConnector:
    def __init__(self, result: ConnectorResult):
        self._result = result
        self.source_name = result.source_name

    def fetch(self) -> ConnectorResult:
        return self._result


def test_external_source_parsers():
    ndma_events = NdmaSachetConnector().parse_rss_xml(SAMPLE_NDMA_RSS)
    assert len(ndma_events) == 1
    assert ndma_events[0].disaster_type == "Flood"
    assert ndma_events[0].severity == "Critical"
    assert ndma_events[0].state == "Assam"
    assert ndma_events[0].verification_status == "Official Government Warning"
    assert ndma_events[0].latitude == 26.95

    eonet_events = NasaEonetConnector().parse_eonet_json(SAMPLE_EONET_JSON)
    assert len(eonet_events) == 1  # Out-of-India event filtered out
    assert eonet_events[0].external_source_id == "EONET_IND_1"
    assert eonet_events[0].verification_status == "Satellite or Event Detection"
    assert eonet_events[0].severity is None


def test_source_connection_failure_isolation_and_two_connected_sources(client, db_session):
    failing = _StubConnector(
        ConnectorResult(
            source_name="NDMA SACHET",
            endpoint_url="https://sachet.ndma.gov.in/cap_public_website/rss/rss_india.xml",
            requires_credentials=False,
            credentials_configured=True,
            status="unavailable",
            error_message="SSL certificate verify failed",
        )
    )
    working = _StubConnector(
        ConnectorResult(
            source_name="NASA EONET",
            endpoint_url="https://eonet.gsfc.nasa.gov/api/v3/events",
            requires_credentials=False,
            credentials_configured=True,
            status="connected",
            events=NasaEonetConnector().parse_eonet_json(SAMPLE_EONET_JSON),
        )
    )

    res = disaster_intelligence_service.sync_all_sources(
        db_session, scenario_id="iso_fail", connectors=[failing, working]
    )
    assert res.new_events_created == 1
    statuses = {s.source_name: s for s in res.sources}
    assert set(statuses.keys()) == {"NDMA SACHET", "NASA EONET"}
    assert statuses["NDMA SACHET"].status == "unavailable"
    assert statuses["NASA EONET"].status == "connected"

    # When both NDMA SACHET and NASA EONET succeed, summary reports 2/2 connected sources
    ndma_ok = _StubConnector(
        ConnectorResult(
            source_name="NDMA SACHET",
            endpoint_url="https://sachet.ndma.gov.in/cap_public_website/rss/rss_india.xml",
            requires_credentials=False,
            credentials_configured=True,
            status="connected",
            events=NdmaSachetConnector().parse_rss_xml(SAMPLE_NDMA_RSS),
        )
    )
    disaster_intelligence_service.sync_all_sources(
        db_session, scenario_id="iso_fail", connectors=[ndma_ok, working]
    )
    summary = client.get("/api/disaster-intelligence/summary?scenario_id=iso_fail").json()
    assert summary["connected_sources_count"] == 2
    assert summary["total_sources_count"] == 2
    assert all(s["source_name"] != "IMD" for s in summary["sources"])


def test_scheduled_collection_loop_runs_and_stops():
    stop_event = asyncio.Event()
    calls = []

    def _fake_sync(db):
        calls.append("scheduled")
        stop_event.set()

    with patch("app.services.disaster_scheduler.disaster_intelligence_service.sync_scheduled_sources", side_effect=_fake_sync):
        asyncio.run(run_disaster_polling_loop(stop_event))
    assert calls == ["scheduled"]


def test_scheduled_sync_targets_india_real_world_and_preserves_original(db_session):
    evt = ParsedExternalEvent(
        external_source_id="EONET-SCHED-1",
        source_name="NASA EONET",
        source_reference_url="https://eonet.gsfc.nasa.gov/api/v3/events/EONET-SCHED-1",
        disaster_type="Flood",
        event_title="Assam Flood Observation",
        state="Assam",
        latitude=26.95,
        longitude=94.16,
        severity=None,
        event_status="Active",
        verification_status="Satellite or Event Detection",
        geographic_confidence="Exact Coordinates",
    )
    stub = _StubConnector(
        ConnectorResult("NASA EONET", "https://eonet.gsfc.nasa.gov", False, True, "connected", [evt])
    )
    before_orig = db_session.query(DisasterEvent).filter(DisasterEvent.scenario_id == "original").count()
    responses = disaster_intelligence_service.sync_scheduled_sources(db_session, connectors=[stub])
    assert len(responses) == 1
    assert responses[0].scenario_id == "india_real_world"
    assert responses[0].new_events_created == 1
    after_orig = db_session.query(DisasterEvent).filter(DisasterEvent.scenario_id == "original").count()
    assert after_orig == before_orig


def test_deduplication_updates_closure_and_alert_lifecycle(client, db_session):
    v = AffectedVillage(
        scenario_id="intel_life",
        name="Majuli",
        district="Majuli",
        state="Assam",
        latitude=26.95,
        longitude=94.16,
        population=5000,
        is_active=True,
    )
    db_session.add(v)
    db_session.flush()

    evt = ParsedExternalEvent(
        external_source_id="NDMA-900",
        source_name="NDMA SACHET",
        source_reference_url="https://sachet.ndma.gov.in/alert/900",
        disaster_type="Flood",
        event_title="Flood Warning in Majuli, Assam",
        description="Initial warning",
        state="Assam",
        district="Majuli",
        latitude=26.95,
        longitude=94.16,
        severity="High",
        event_status="Active",
        verification_status="Official Government Warning",
        geographic_confidence="Exact Coordinates",
    )
    c1 = _StubConnector(ConnectorResult("NDMA SACHET", "https://sachet.ndma.gov.in", False, True, "connected", [evt]))

    # 1. Initial sync creates 1 event and 1 alert
    r1 = disaster_intelligence_service.sync_all_sources(db_session, "intel_life", [c1])
    assert r1.new_events_created == 1
    assert r1.alerts_created == 1

    # 2. Duplicate sync does not create duplicate event or duplicate alert
    r2 = disaster_intelligence_service.sync_all_sources(db_session, "intel_life", [c1])
    assert r2.new_events_created == 0
    assert r2.alerts_created == 0
    assert db_session.query(DisasterEvent).filter(DisasterEvent.scenario_id == "intel_life").count() == 1
    assert db_session.query(EmergencyAlert).filter(EmergencyAlert.scenario_id == "intel_life").count() == 1

    # 3. Acknowledge alert — acknowledgement must NOT close the event
    alert = db_session.query(EmergencyAlert).filter(EmergencyAlert.scenario_id == "intel_life").first()
    alert.status = "Acknowledged"
    alert.is_acknowledged = True
    db_session.flush()

    # 4. Event update changes severity to Critical without creating duplicate alert
    evt_upd = ParsedExternalEvent(**{**evt.__dict__, "severity": "Critical", "description": "Water rising fast"})
    c2 = _StubConnector(ConnectorResult("NDMA SACHET", "https://sachet.ndma.gov.in", False, True, "connected", [evt_upd]))
    r3 = disaster_intelligence_service.sync_all_sources(db_session, "intel_life", [c2])
    assert r3.events_updated == 1
    assert r3.alerts_updated == 1
    db_session.refresh(alert)
    assert alert.severity == "Critical"
    assert alert.status == "Acknowledged"

    # 5. Source closure resolves linked alert
    evt_closed = ParsedExternalEvent(**{**evt_upd.__dict__, "event_status": "Closed"})
    c3 = _StubConnector(ConnectorResult("NDMA SACHET", "https://sachet.ndma.gov.in", False, True, "connected", [evt_closed]))
    r4 = disaster_intelligence_service.sync_all_sources(db_session, "intel_life", [c3])
    assert r4.events_closed == 1
    assert r4.alerts_resolved == 1
    db_session.refresh(alert)
    assert alert.status == "Resolved"


def test_scenario_isolation_missing_coords_and_unverified_satellite_handling(client, db_session):
    sat_evt = ParsedExternalEvent(
        external_source_id="EONET-SAT-1",
        source_name="NASA EONET",
        source_reference_url="https://eonet.gsfc.nasa.gov/api/v3/events/EONET-SAT-1",
        disaster_type="Flood",
        event_title="Satellite flood signature",
        state="Bihar",
        latitude=None,
        longitude=None,
        severity=None,
        event_status="Active",
        verification_status="Satellite or Event Detection",
        geographic_confidence="Unverified / Missing",
    )
    c_sat = _StubConnector(ConnectorResult("NASA EONET", "https://eonet.gsfc.nasa.gov", False, True, "connected", [sat_evt]))
    res = disaster_intelligence_service.sync_all_sources(db_session, "intel_sat", [c_sat])
    assert res.new_events_created == 1
    assert res.alerts_created == 0  # Unverified satellite event must NOT auto-create EmergencyAlert

    # Scenario isolation: other scenario sees 0 events
    other_events = client.get("/api/disaster-intelligence/events?scenario_id=original").json()
    assert all(e["external_source_id"] != "EONET-SAT-1" for e in other_events)

    # Missing coordinates must NOT be plotted on Analytics & Maps
    analytics = client.get("/api/analytics/overview?scenario_id=intel_sat").json()
    assert analytics["disaster_events_geo"] == []


def test_assistance_assessment_and_optimization_priority_integration(client, db_session):
    wh = Warehouse(scenario_id="intel_opt", name="Guwahati Depot", address="Assam", latitude=26.14, longitude=91.73, is_active=True)
    v1 = AffectedVillage(scenario_id="intel_opt", name="Majuli", district="Majuli", state="Assam", latitude=26.95, longitude=94.16, population=1000, is_active=True)
    v2 = AffectedVillage(scenario_id="intel_opt", name="Jorhat", district="Jorhat", state="Assam", latitude=26.75, longitude=94.22, population=1000, is_active=True)
    sup = ReliefSupply(scenario_id="intel_opt", name="Water", category="Water", unit="Litres")
    db_session.add_all([wh, v1, v2, sup])
    db_session.flush()

    db_session.add(WarehouseInventory(scenario_id="intel_opt", warehouse_id=wh.id, supply_id=sup.id, available_quantity=50.0))
    db_session.add(VillageDemand(scenario_id="intel_opt", village_id=v1.id, supply_id=sup.id, required_quantity=50.0, urgency_level="Low"))
    db_session.add(VillageDemand(scenario_id="intel_opt", village_id=v2.id, supply_id=sup.id, required_quantity=50.0, urgency_level="Medium"))
    db_session.add(TransportationCost(scenario_id="intel_opt", warehouse_id=wh.id, village_id=v1.id, cost_per_unit=15.0))
    db_session.add(TransportationCost(scenario_id="intel_opt", warehouse_id=wh.id, village_id=v2.id, cost_per_unit=10.0))
    db_session.flush()

    # Unverified satellite event on Jorhat must NOT elevate Jorhat
    sat_jorhat = ParsedExternalEvent(
        external_source_id="SAT-JORHAT",
        source_name="NASA EONET",
        source_reference_url=None,
        disaster_type="Flood",
        event_title="Unverified Flood Signature Jorhat",
        state="Assam",
        district="Jorhat",
        latitude=26.75,
        longitude=94.22,
        severity=None,
        event_status="Active",
        verification_status="Satellite or Event Detection",
        geographic_confidence="Exact Coordinates",
    )
    # Official warning on Majuli MUST elevate Majuli from Low -> Critical
    off_majuli = ParsedExternalEvent(
        external_source_id="NDMA-MAJULI",
        source_name="NDMA SACHET",
        source_reference_url="https://sachet.ndma.gov.in/majuli",
        disaster_type="Flood",
        event_title="Official Critical Flood Warning Majuli",
        state="Assam",
        district="Majuli",
        latitude=26.95,
        longitude=94.16,
        severity="Critical",
        event_status="Active",
        verification_status="Official Government Warning",
        geographic_confidence="Exact Coordinates",
    )
    disaster_intelligence_service.sync_all_sources(
        db_session,
        "intel_opt",
        [
            _StubConnector(ConnectorResult("NASA EONET", "https://eonet.gsfc.nasa.gov", False, True, "connected", [sat_jorhat])),
            _StubConnector(ConnectorResult("NDMA SACHET", "https://sachet.ndma.gov.in", False, True, "connected", [off_majuli])),
        ],
    )

    # Assistance assessment starts unverified, then accepts verified field assessment
    evts = client.get("/api/disaster-intelligence/events?scenario_id=intel_opt").json()
    majuli_evt = next(e for e in evts if e["external_source_id"] == "NDMA-MAJULI")
    assert majuli_evt["has_verified_assessment"] is False

    assess_resp = client.post(
        f"/api/disaster-intelligence/events/{majuli_evt['id']}/assessments?scenario_id=intel_opt",
        json={
            "assessment_type": "Field-Reported",
            "drinking_water_needed": True,
            "drinking_water_notes": "Handpumps submerged",
            "assessor_name": "DDMA Officer",
            "source_reference": "DDMA Majuli SitRep",
        },
    )
    assert assess_resp.status_code == 200
    assert assess_resp.json()["has_verified_assessment"] is True

    # Optimization elevates Majuli (Low -> Critical) and ignores unverified satellite Jorhat
    opt_resp = client.post("/api/optimization/solve?scenario_id=intel_opt", json={})
    assert opt_resp.status_code == 201
    opt_data = opt_resp.json()
    prio_map = {p["village_name"]: p for p in opt_data["village_priority_summary"]}
    assert prio_map["Majuli"]["final_priority"] == "Critical"
    assert prio_map["Majuli"]["priority_adjusted"] is True
    assert prio_map["Jorhat"]["priority_adjusted"] is False


def test_broad_proximity_remains_informational_and_map_plots_valid_events(client, db_session):
    v = AffectedVillage(
        scenario_id="intel_prox",
        name="Kochi",
        district="Ernakulam",
        state="Kerala",
        latitude=9.93,
        longitude=76.26,
        population=5000,
        is_active=True,
    )
    db_session.add(v)
    db_session.flush()

    # ~15 km away (0.14 deg): broad proximity must NOT auto-link to Kochi
    broad_evt = ParsedExternalEvent(
        external_source_id="NDMA-BROAD-1",
        source_name="NDMA SACHET",
        source_reference_url="https://sachet.ndma.gov.in/broad-1",
        disaster_type="Heavy Rainfall",
        event_title="Heavy Rainfall Advisory near Ernakulam Coast",
        state="Kerala",
        district="Ernakulam",
        latitude=10.07,
        longitude=76.26,
        severity="Moderate",
        event_status="Active",
        verification_status="Official Government Warning",
        geographic_confidence="Exact Coordinates",
    )
    stub = _StubConnector(
        ConnectorResult("NDMA SACHET", "https://sachet.ndma.gov.in", False, True, "connected", [broad_evt])
    )
    disaster_intelligence_service.sync_all_sources(db_session, "intel_prox", [stub])

    ev = (
        db_session.query(DisasterEvent)
        .filter(DisasterEvent.scenario_id == "intel_prox", DisasterEvent.external_source_id == "NDMA-BROAD-1")
        .first()
    )
    assert ev.matched_village_id is None
    assert "Uncertain proximity" in ev.location_match_note
    assert "informational only" in ev.location_match_note

    # Valid coordinates MUST still be plotted on Analytics & Maps
    analytics = client.get("/api/analytics/overview?scenario_id=intel_prox").json()
    assert len(analytics["disaster_events_geo"]) == 1
    assert analytics["disaster_events_geo"][0]["external_source_id"] if "external_source_id" in analytics["disaster_events_geo"][0] else True
    assert analytics["disaster_events_geo"][0]["verification_status"] == "Official Government Warning"


def test_ndma_ssl_error_diagnostics():
    import httpx

    with patch(
        "app.services.disaster_connectors.httpx.Client.get",
        side_effect=httpx.ConnectError("[SSL: CERTIFICATE_VERIFY_FAILED] unable to get local issuer certificate"),
    ):
        ndma_res = NdmaSachetConnector().fetch()
        assert ndma_res.status == "unavailable"
        assert "SSL certificate verification failed" in ndma_res.error_message


def test_ndma_cap_xml_sachet_html_index_html_error_malformed_xml_and_http_failure():
    import httpx

    connector = NdmaSachetConnector()

    # 1. Valid CAP 1.2 XML with namespaces and missing optional polygon/description
    cap_xml = """<?xml version="1.0" encoding="UTF-8"?>
    <cap:alert xmlns:cap="urn:oasis:names:tc:emergency:cap:1.2">
      <cap:identifier>IN-CAP-555</cap:identifier>
      <cap:sender>Assam-SDMA</cap:sender>
      <cap:sent>2026-12-11T16:36:07+05:30</cap:sent>
      <cap:msgType>Alert</cap:msgType>
      <cap:info>
        <cap:event>Flood</cap:event>
        <cap:severity>Severe</cap:severity>
        <cap:headline>River Brahmaputra Flood Warning in Dibrugarh</cap:headline>
        <cap:area><cap:areaDesc>Dibrugarh</cap:areaDesc></cap:area>
      </cap:info>
    </cap:alert>"""
    cap_events = connector.parse_response(cap_xml, content_type="text/xml")
    assert len(cap_events) == 1
    assert cap_events[0].external_source_id == "IN-CAP-555"
    assert cap_events[0].disaster_type == "Flood"
    assert cap_events[0].severity == "High"
    assert cap_events[0].state == "Assam"
    assert cap_events[0].district == "Dibrugarh"

    # 2. NDMA SACHET HTML index (as served by sachet.ndma.gov.in/cap_public_website/rss/rss_india.xml)
    sachet_html = """<html><head><META http-equiv="Content-Type" content="text/html; charset=UTF-8"></head>
    <body><dl>
      <dd><a href="https://sachet.ndma.gov.in/cap_public_website/FetchXMLFile?identifier=1796986216243011">Flood warning for Assam</a></dd>
      <dt><br><span class="comments">Fri, 11 Dec 2026 11:06:10 GMT</span></dt>
    </dl></body></html>"""
    idx_events = connector.parse_response(sachet_html, content_type="text/html;charset=UTF-8")
    assert len(idx_events) == 1
    assert idx_events[0].external_source_id == "1796986216243011"
    assert idx_events[0].disaster_type == "Flood"
    assert idx_events[0].state == "Assam"

    # 3. Generic HTML error page MUST NOT be treated as connected
    html_error_resp = httpx.Response(
        status_code=200,
        headers={"content-type": "text/html"},
        text="<html><body><h1>502 Bad Gateway</h1><p>Portal maintenance</p></body></html>",
        request=httpx.Request("GET", "https://sachet.ndma.gov.in/cap_public_website/rss/rss_india.xml"),
    )
    with patch("app.services.disaster_connectors.httpx.Client.get", return_value=html_error_resp):
        res_html_err = connector.fetch()
        assert res_html_err.status == "error"
        assert "HTML page without valid CAP" in res_html_err.error_message

    # 4. Malformed XML MUST return status="error"
    bad_xml_resp = httpx.Response(
        status_code=200,
        headers={"content-type": "application/xml"},
        text="<rss><channel><item><title>Broken</rss>",
        request=httpx.Request("GET", "https://sachet.ndma.gov.in/cap_public_website/rss/rss_india.xml"),
    )
    with patch("app.services.disaster_connectors.httpx.Client.get", return_value=bad_xml_resp):
        res_bad_xml = connector.fetch()
        assert res_bad_xml.status == "error"
        assert "parse error" in res_bad_xml.error_message.lower()

    # 5. HTTP 500 failure MUST return status="unavailable"
    http_500_resp = httpx.Response(
        status_code=500,
        text="Internal Server Error",
        request=httpx.Request("GET", "https://sachet.ndma.gov.in/cap_public_website/rss/rss_india.xml"),
    )
    with patch("app.services.disaster_connectors.httpx.Client.get", return_value=http_500_resp):
        res_500 = connector.fetch()
        assert res_500.status == "unavailable"
        assert "HTTP error (500)" in res_500.error_message
