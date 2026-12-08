from datetime import datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import uuid4

from app.models.enums import EventStatus
from app.services.connector_service import ConnectorService


async def test_county_reconciliation_preserves_separate_sittings_and_holidays():
    start = datetime(2026, 12, 14, 16)
    later = start.replace(hour=18)
    def row(title):
        return SimpleNamespace(title=title, start_date=start, status=EventStatus.ACTIVE)

    retained = row("Board of Supervisors Special Meeting - Off-site Retreat")
    duplicate = row("Board of Supervisors Special Meeting")
    holiday = row("Christmas Day")
    db = AsyncMock()
    db.scalars.return_value = [retained, duplicate, holiday]
    service = ConnectorService(db)
    connector = SimpleNamespace(id=uuid4(), tenant_id=uuid4())
    title = "Board of Supervisors — Westmoreland County"
    feed = [{"title": title, "start_date": start}, {"title": title, "start_date": later}]
    assert await service._reconcile_county_meetings(connector, feed) == [feed[1]]
    assert retained.status == holiday.status == EventStatus.ACTIVE
    assert duplicate.status == EventStatus.CANCELLED


async def test_mytown_ignores_duplicate_uids_but_keeps_other_boards(monkeypatch):
    from app.services import connector_service as module
    from unittest.mock import MagicMock

    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:MyTown"]
    for uid, title in enumerate(("Electoral Board", "Electoral Board", "Planning Commission")):
        lines.extend(("BEGIN:VEVENT", f"UID:{uid}", "DTSTART:20261214T160000",
                      f"SUMMARY:{title} — Westmoreland County", "END:VEVENT"))
    lines.append("END:VCALENDAR")
    response = MagicMock(text="\r\n".join(lines))
    client = MagicMock()
    client.__aenter__.return_value.get = AsyncMock(return_value=response)
    monkeypatch.setattr(module.httpx, "AsyncClient", lambda **kwargs: client)
    service = ConnectorService(AsyncMock())
    assert len(await service._parse_ics(module._COUNTY_MEETINGS_URL)) == 2
    assert len(await service._parse_ics("https://example.com/other.ics")) == 3
