# FEAT-014: импорт GPX/TCX/FIT, дедупликация, трек иList/Detail/PATCH.

import re
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import UUID, uuid4

import pytest
from httpx import ASGITransport, AsyncClient, Response
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

import app.presentation.api.dependencies as dependencies_module
from app.core.time import now_utc
from app.infrastructure.persistence.models import WorkoutORM, WorkoutTrackORM
from app.presentation.main import create_app
from tests.conftest import build_test_settings
from tests.factories import WorkoutPayloadFactory
from tests.integration.helpers import idempotent, iso, register_user

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "workouts"


def _fixture(name: str) -> bytes:
    return (FIXTURES / name).read_bytes()


class RecordingLogger:
    def __init__(self) -> None:
        self.entries: list[tuple[str, dict[str, object]]] = []

    def info(self, event: str, **kwargs: object) -> None:
        self.entries.append((event, dict(kwargs)))

    def warning(self, event: str, **kwargs: object) -> None:
        self.entries.append((event, dict(kwargs)))

    def error(self, event: str, **kwargs: object) -> None:
        self.entries.append((event, dict(kwargs)))


async def _upload(
    client: AsyncClient,
    headers: dict[str, str],
    name: str,
    content: bytes,
    **form: str,
) -> Response:
    return await client.post(
        "/api/v2/workouts/import",
        headers=headers,
        files={"file": (name, content, "application/octet-stream")},
        data=form,
    )


def _gpx(
    *,
    point_count: int,
    started_at: datetime,
    seconds_step: int = 10,
    lon_step: float = 0.00001,
    with_gps: bool = True,
) -> bytes:
    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<gpx version="1.1" creator="waytorest-tests" '
        'xmlns="http://www.topografix.com/GPX/1/1" '
        'xmlns:gpxtpx="http://www.garmin.com/xmlschemas/TrackPointExtension/v1">',
        "  <trk>",
        "    <name>Сгенерированная тренировка</name>",
        "    <type>running</type>",
        "    <trkseg>",
    ]
    for index in range(point_count):
        moment = started_at + timedelta(seconds=seconds_step * index)
        timestamp = moment.isoformat().replace("+00:00", "Z")
        if with_gps:
            lat = 55.7558
            lon = 37.6173 + lon_step * index
        else:
            lat = 0.0
            lon = 0.0
        lines.append(
            f'      <trkpt lat="{lat:.6f}" lon="{lon:.6f}"><ele>{100 + index * 0.1}</ele>'
            f"<time>{timestamp}</time><extensions><gpxtpx:TrackPointExtension>"
            f"<gpxtpx:hr>{140 + index % 10}</gpxtpx:hr></gpxtpx:TrackPointExtension>"
            "</extensions></trkpt>"
        )
    lines += ["    </trkseg>", "  </trk>", "</gpx>", ""]
    return "\n".join(lines).encode("utf-8")


async def test_import_gpx_creates_workout_with_track(
    client: AsyncClient,
    auth_headers: dict[str, str],
) -> None:
    response = await _upload(client, auth_headers, "run.gpx", _fixture("run.gpx"))
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["already_imported"] is False
    assert body["warnings"] == []
    workout = body["workout"]
    assert workout["source"] == "GPX"
    assert workout["kind"] == "RUNNING"
    assert workout["title"] == "Утренняя пробежка"
    assert workout["duration_minutes"] == 10
    assert workout["moving_time_seconds"] == 600
    assert workout["calories"] is None
    assert workout["distance_km"] == pytest.approx(1.5, abs=0.15)
    assert workout["average_heart_rate"] == 144
    assert workout["max_heart_rate"] == 149
    assert workout["elevation_gain_m"] == pytest.approx(30.0, abs=1.0)
    assert workout["average_speed_kmh"] > 0
    assert workout["max_speed_kmh"] > 0
    track = workout["track"]
    assert track["has_gps"] is True
    assert track["point_count"] == 61
    assert track["file_name"] == "run.gpx"
    assert len(track["route"]) == 61
    assert len(track["splits"]) == 2
    assert track["splits"][0]["duration_seconds"] == 400
    assert track["splits"][1]["distance_km"] == pytest.approx(0.5, abs=0.1)
    assert set(track["samples"]) >= {"time_s", "distance_m", "elevation_m", "heart_rate"}

    detail = await client.get(
        f"/api/v2/workouts/{workout['id']}",
        headers=auth_headers,
    )
    assert detail.status_code == 200, detail.text
    assert detail.json()["track"] == track

    listed = await client.get("/api/v2/workouts", headers=auth_headers)
    assert listed.status_code == 200, listed.text
    item = listed.json()["items"][0]
    assert item["source"] == "GPX"
    assert "track" not in item


async def test_import_tcx_cycling_and_kind_override(
    client: AsyncClient,
    auth_headers: dict[str, str],
) -> None:
    response = await _upload(
        client,
        auth_headers,
        "ride.tcx",
        _fixture("ride.tcx"),
        title="Велопрогулка",
    )
    assert response.status_code == 201, response.text
    workout = response.json()["workout"]
    assert workout["source"] == "TCX"
    assert workout["kind"] == "CYCLING"
    assert workout["title"] == "Велопрогулка"
    assert workout["calories"] == 120
    assert workout["average_heart_rate"] == 144
    assert workout["max_heart_rate"] == 149
    assert workout["distance_km"] == pytest.approx(1.5, abs=0.01)
    assert len(workout["track"]["route"]) == 61
    assert len(workout["track"]["splits"]) == 2

    overridden = await _upload(
        client,
        auth_headers,
        "run.tcx",
        _fixture("run.tcx"),
        kind="HIKING",
    )
    assert overridden.status_code == 201, overridden.text
    assert overridden.json()["workout"]["kind"] == "HIKING"
    assert overridden.json()["workout"]["calories"] == 90


async def test_import_fit(client: AsyncClient, auth_headers: dict[str, str]) -> None:
    response = await _upload(
        client,
        auth_headers,
        "activity.fit",
        _fixture("activity.fit"),
    )
    assert response.status_code == 201, response.text
    body = response.json()
    workout = body["workout"]
    assert workout["source"] == "FIT"
    assert workout["kind"] == "CYCLING"
    assert workout["title"] == "activity"
    assert workout["duration_minutes"] == 196
    assert workout["distance_km"] == pytest.approx(88.8, abs=0.1)
    assert workout["calories"] == 2045
    assert workout["average_heart_rate"] == 166
    assert workout["max_heart_rate"] == 191
    track = workout["track"]
    assert track["has_gps"] is True
    assert track["point_count"] == 3098
    assert len(track["route"]) > 1000
    assert len(track["splits"]) > 10
    assert body["warnings"] == []


async def test_import_duplicate_returns_existing(
    client: AsyncClient,
    auth_headers: dict[str, str],
) -> None:
    first = await _upload(
        client,
        auth_headers,
        "run.gpx",
        _fixture("run.gpx"),
        title="Первая",
    )
    assert first.status_code == 201, first.text
    second = await _upload(
        client,
        auth_headers,
        "run.gpx",
        _fixture("run.gpx"),
        title="Другая",
        kind="CYCLING",
    )
    assert second.status_code == 200, second.text
    assert second.json()["already_imported"] is True
    assert second.json()["workout"]["id"] == first.json()["workout"]["id"]
    assert second.json()["workout"]["kind"] == "RUNNING"
    assert second.json()["workout"]["title"] == "Первая"

    listed = await client.get("/api/v2/workouts", headers=auth_headers)
    assert listed.status_code == 200, listed.text
    assert len(listed.json()["items"]) == 1


async def test_import_rejects_bad_files(
    client: AsyncClient,
    auth_headers: dict[str, str],
) -> None:
    unsupported = await _upload(client, auth_headers, "notes.txt", b"hello")
    assert unsupported.status_code == 422, unsupported.text
    assert unsupported.json()["error_code"] == "WORKOUT_IMPORT_UNSUPPORTED_FORMAT"

    invalid = await _upload(client, auth_headers, "bad.gpx", b"<gpx><trk>")
    assert invalid.status_code == 422, invalid.text
    assert invalid.json()["error_code"] == "WORKOUT_IMPORT_INVALID_FILE"

    invalid_fit = await _upload(client, auth_headers, "bad.fit", b"not a fit file")
    assert invalid_fit.status_code == 422, invalid_fit.text
    assert invalid_fit.json()["error_code"] == "WORKOUT_IMPORT_INVALID_FILE"

    empty = await _upload(client, auth_headers, "empty.gpx", b"")
    assert empty.status_code == 422, empty.text
    assert empty.json()["error_code"] == "WORKOUT_IMPORT_INVALID_FILE"

    no_gps = await _upload(
        client,
        auth_headers,
        "no-gps.gpx",
        _gpx(
            point_count=5,
            started_at=datetime(2024, 5, 2, 7, 0, tzinfo=UTC),
            with_gps=False,
        ),
    )
    assert no_gps.status_code == 422, no_gps.text
    assert no_gps.json()["error_code"] == "WORKOUT_IMPORT_INVALID_FILE"

    missing = await client.post(
        "/api/v2/workouts/import",
        headers=auth_headers,
        data={"title": "Без файла"},
    )
    assert missing.status_code == 422

    listed = await client.get("/api/v2/workouts", headers=auth_headers)
    assert listed.status_code == 200, listed.text
    assert listed.json()["items"] == []


async def test_import_rejects_oversize_file(
    database_url: str,
    isolated_sessionmaker: async_sessionmaker[AsyncSession],
    jwt_key_paths: tuple[Path, Path],
) -> None:
    settings = build_test_settings(database_url, jwt_key_paths).model_copy(
        update={"workout_import_max_bytes": 1024}
    )
    application = create_app(settings)
    application.state.sessionmaker = isolated_sessionmaker
    try:
        async with AsyncClient(
            transport=ASGITransport(app=application),
            base_url="http://test",
        ) as client:
            _, headers = await register_user(client)
            response = await _upload(
                client,
                headers,
                "run.gpx",
                _fixture("run.gpx"),
            )
            assert response.status_code == 413, response.text
            assert response.json()["error_code"] == "PAYLOAD_TOO_LARGE"
            assert response.json()["details"]["limit_bytes"] == 1024
    finally:
        await application.state.engine.dispose()


async def test_imported_workout_ownership(
    client: AsyncClient,
    auth_headers: dict[str, str],
) -> None:
    created = await _upload(client, auth_headers, "run.gpx", _fixture("run.gpx"))
    assert created.status_code == 201, created.text
    workout_id = created.json()["workout"]["id"]
    _, other_headers = await register_user(client)

    status = await client.get(f"/api/v2/workouts/{workout_id}", headers=other_headers)
    assert status.status_code == 404
    assert status.json()["error_code"] == "WORKOUT_NOT_FOUND"

    patch = await client.patch(
        f"/api/v2/workouts/{workout_id}",
        headers=other_headers,
        json={"kind": "RUNNING", "title": "Чужая"},
    )
    assert patch.status_code == 404

    delete = await client.delete(f"/api/v2/workouts/{workout_id}", headers=other_headers)
    assert delete.status_code == 404

    listed = await client.get("/api/v2/workouts", headers=other_headers)
    assert listed.status_code == 200
    assert listed.json()["items"] == []


async def test_list_filters_and_cursor(
    client: AsyncClient,
    auth_headers: dict[str, str],
) -> None:
    gpx = await _upload(client, auth_headers, "run.gpx", _fixture("run.gpx"))
    tcx = await _upload(client, auth_headers, "ride.tcx", _fixture("ride.tcx"))
    assert gpx.status_code == 201, gpx.text
    assert tcx.status_code == 201, tcx.text

    by_kind = await client.get(
        "/api/v2/workouts",
        headers=auth_headers,
        params={"kind": "CYCLING"},
    )
    assert by_kind.status_code == 200, by_kind.text
    assert [item["id"] for item in by_kind.json()["items"]] == [tcx.json()["workout"]["id"]]

    by_source = await client.get(
        "/api/v2/workouts",
        headers=auth_headers,
        params={"source": "GPX"},
    )
    assert by_source.status_code == 200, by_source.text
    assert [item["id"] for item in by_source.json()["items"]] == [gpx.json()["workout"]["id"]]

    combined = await client.get(
        "/api/v2/workouts",
        headers=auth_headers,
        params={"kind": "RUNNING", "source": "GPX"},
    )
    assert combined.status_code == 200, combined.text
    assert len(combined.json()["items"]) == 1

    by_date = await client.get(
        "/api/v2/workouts",
        headers=auth_headers,
        params={"started_from": "2030-01-01T00:00:00Z"},
    )
    assert by_date.status_code == 200, by_date.text
    assert by_date.json()["items"] == []

    first_page = await client.get(
        "/api/v2/workouts",
        headers=auth_headers,
        params={"limit": 1},
    )
    assert first_page.status_code == 200, first_page.text
    assert first_page.json()["has_more"] is True
    cursor = first_page.json()["next_cursor"]

    second_page = await client.get(
        "/api/v2/workouts",
        headers=auth_headers,
        params={"limit": 1, "cursor": cursor},
    )
    assert second_page.status_code == 200, second_page.text
    assert second_page.json()["items"][0]["id"] != first_page.json()["items"][0]["id"]

    changed_filter = await client.get(
        "/api/v2/workouts",
        headers=auth_headers,
        params={"limit": 1, "cursor": cursor, "source": "GPX"},
    )
    assert changed_filter.status_code == 400
    assert changed_filter.json()["error_code"] == "INVALID_CURSOR"


async def test_detail_returns_track_and_manual_workout_has_none(
    client: AsyncClient,
    auth_headers: dict[str, str],
) -> None:
    imported = await _upload(client, auth_headers, "run.gpx", _fixture("run.gpx"))
    assert imported.status_code == 201, imported.text
    workout_id = imported.json()["workout"]["id"]
    detail = await client.get(f"/api/v2/workouts/{workout_id}", headers=auth_headers)
    assert detail.status_code == 200, detail.text
    track = detail.json()["track"]
    assert track is not None
    assert track["route"] == imported.json()["workout"]["track"]["route"]
    assert track["splits"] == imported.json()["workout"]["track"]["splits"]

    payload = WorkoutPayloadFactory.build(
        kind="RUNNING",
        started_at=iso(now_utc() - timedelta(hours=1)),
    )
    manual = await client.post(
        "/api/v2/workouts",
        headers=idempotent(auth_headers),
        json=payload,
    )
    assert manual.status_code == 201, manual.text
    manual_detail = await client.get(
        f"/api/v2/workouts/{manual.json()['id']}",
        headers=auth_headers,
    )
    assert manual_detail.status_code == 200, manual_detail.text
    assert manual_detail.json()["track"] is None
    assert manual_detail.json()["source"] == "MANUAL"


async def test_patch_imported_workout(
    client: AsyncClient,
    auth_headers: dict[str, str],
) -> None:
    imported = await _upload(client, auth_headers, "run.gpx", _fixture("run.gpx"))
    assert imported.status_code == 201, imported.text
    workout_id = imported.json()["workout"]["id"]

    updated = await client.patch(
        f"/api/v2/workouts/{workout_id}",
        headers=auth_headers,
        json={
            "kind": "RUNNING",
            "title": "Новое название",
            "calories": 350,
            "notes": "Комментарий",
            "duration_minutes": 12,
            "details": {"rpe": 7, "heart_rate_avg": 150},
        },
    )
    assert updated.status_code == 200, updated.text
    body = updated.json()
    assert body["title"] == "Новое название"
    assert body["calories"] == 350
    assert body["notes"] == "Комментарий"
    assert body["duration_minutes"] == 12
    assert body["details"] == {"rpe": 7, "heart_rate_avg": 150}
    assert body["source"] == "GPX"

    kind_change = await client.patch(
        f"/api/v2/workouts/{workout_id}",
        headers=auth_headers,
        json={"kind": "CYCLING"},
    )
    assert kind_change.status_code == 422
    assert kind_change.json()["error_code"] == "VALIDATION_ERROR"

    source_change = await client.patch(
        f"/api/v2/workouts/{workout_id}",
        headers=auth_headers,
        json={"kind": "RUNNING", "source": "MANUAL"},
    )
    assert source_change.status_code == 422

    cleared = await client.patch(
        f"/api/v2/workouts/{workout_id}",
        headers=auth_headers,
        json={"kind": "RUNNING", "distance_km": None},
    )
    assert cleared.status_code == 422


async def test_import_without_gps(
    client: AsyncClient,
    auth_headers: dict[str, str],
) -> None:
    tcx = _fixture("run.tcx")
    without_position = re.sub(rb"<Position>.*?</Position>", b"", tcx, flags=re.S)
    response = await _upload(
        client,
        auth_headers,
        "treadmill.tcx",
        without_position,
    )
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["warnings"] == ["NO_GPS"]
    track = body["workout"]["track"]
    assert track["has_gps"] is False
    assert track["route"] == []
    assert len(track["samples"]["heart_rate"]) == 61
    assert len(track["splits"]) == 2


async def test_import_downsample(
    client: AsyncClient,
    auth_headers: dict[str, str],
) -> None:
    content = _gpx(
        point_count=5100,
        started_at=datetime(2024, 5, 2, 7, 0, tzinfo=UTC),
        seconds_step=1,
        lon_step=0.00001,
    )
    response = await _upload(client, auth_headers, "long.gpx", content)
    assert response.status_code == 201, response.text
    body = response.json()
    assert "TRACK_DOWNSAMPLED" in body["warnings"]
    track = body["workout"]["track"]
    assert track["point_count"] == 5100
    assert len(track["route"]) <= 5000
    assert len(track["samples"]["time_s"]) <= 5000
    assert len(track["splits"]) >= 1


async def test_import_rejects_future_started_at(
    client: AsyncClient,
    auth_headers: dict[str, str],
) -> None:
    future = _gpx(
        point_count=5,
        started_at=datetime(2099, 5, 2, 7, 0, tzinfo=UTC),
    )
    response = await _upload(client, auth_headers, "future.gpx", future)
    assert response.status_code == 422, response.text
    assert response.json()["error_code"] == "WORKOUT_IMPORT_INVALID_FILE"
    listed = await client.get("/api/v2/workouts", headers=auth_headers)
    assert listed.json()["items"] == []


async def test_import_logs_without_sensitive_fields(
    client: AsyncClient,
    auth_headers: dict[str, str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    recorder = RecordingLogger()
    monkeypatch.setattr(dependencies_module, "logger", recorder)
    secret_title = "Секретный заголовок тренировки"
    first = await _upload(
        client,
        auth_headers,
        "run.gpx",
        _fixture("run.gpx"),
        title=secret_title,
    )
    assert first.status_code == 201, first.text
    second = await _upload(client, auth_headers, "run.gpx", _fixture("run.gpx"))
    assert second.status_code == 200, second.text

    events = [event for event, _ in recorder.entries]
    assert events.count("import_workout.entering") == 2
    assert events.count("import_workout.completed") == 2
    allowed_keys = {
        "user_id",
        "file_format",
        "size_bytes",
        "has_title",
        "kind",
        "workout_id",
        "already_imported",
        "warnings_count",
        "error_code",
    }
    for _, fields in recorder.entries:
        assert set(fields).issubset(allowed_keys), fields
    serialized = repr(recorder.entries)
    assert secret_title not in serialized
    assert "run.gpx" not in serialized
    for forbidden in ("latitude", "longitude", "route", "samples", "heart_rate", "calories"):
        assert forbidden not in serialized


async def test_imported_workout_counts_in_rating(
    client: AsyncClient,
    auth_headers: dict[str, str],
) -> None:
    imported = await _upload(client, auth_headers, "run.gpx", _fixture("run.gpx"))
    assert imported.status_code == 201, imported.text
    rating = await client.get("/api/v2/ratings/me", headers=auth_headers)
    assert rating.status_code == 200, rating.text
    assert rating.json()["score"] == imported.json()["workout"]["duration_minutes"]


def _workout_row(
    user_id: UUID,
    **overrides: object,
) -> WorkoutORM:
    values: dict[str, object] = {
        "id": uuid4(),
        "user_id": user_id,
        "kind": "RUNNING",
        "started_at": now_utc() - timedelta(hours=1),
        "duration_minutes": 30,
        "calories": None,
        "distance_km": 5.0,
        "total_volume_kg": None,
        "details": {},
        "notes": None,
        "source": "MANUAL",
    }
    values.update(overrides)
    return WorkoutORM(**values)


async def test_import_db_constraints(
    isolated_sessionmaker: async_sessionmaker[AsyncSession],
    registered_user: dict[str, object],
) -> None:
    user_id = UUID(str(registered_user["id"]))
    invalid_overrides: list[dict[str, object]] = [
        {"source": "STRAVA"},
        {"source": "GPX", "external_id": None, "imported_at": now_utc()},
        {"source": "GPX", "external_id": "x", "imported_at": None},
        {"source": "MANUAL", "external_id": "x"},
        {"kind": "CYCLING", "distance_km": None},
        {"kind": "OTHER", "total_volume_kg": 1.0},
        {"title": ""},
        {"average_heart_rate": 20},
        {"max_heart_rate": 300},
        {"elevation_gain_m": -1.0},
        {"moving_time_seconds": -1},
    ]
    for overrides in invalid_overrides:
        async with isolated_sessionmaker() as session:
            session.add(_workout_row(user_id, **overrides))
            with pytest.raises(IntegrityError):
                await session.flush()
            await session.rollback()

    async with isolated_sessionmaker() as session:
        session.add(
            _workout_row(
                user_id,
                source="GPX",
                external_id="same-hash",
                imported_at=now_utc(),
            )
        )
        await session.flush()
        session.add(
            _workout_row(
                user_id,
                source="GPX",
                external_id="same-hash",
                imported_at=now_utc(),
            )
        )
        with pytest.raises(IntegrityError):
            await session.flush()
        await session.rollback()

    async with isolated_sessionmaker() as session:
        session.add(
            WorkoutTrackORM(
                workout_id=uuid4(),
                route=[],
                samples={},
                splits=[],
                has_gps=False,
                point_count=1,
                file_name=None,
                created_at=now_utc(),
            )
        )
        with pytest.raises(IntegrityError):
            await session.flush()
        await session.rollback()

    async with isolated_sessionmaker() as session:
        workout = _workout_row(user_id)
        session.add(workout)
        await session.flush()
        session.add(
            WorkoutTrackORM(
                workout_id=workout.id,
                route=[[55.0, 37.0]],
                samples={"time_s": [0]},
                splits=[],
                has_gps=True,
                point_count=1,
                file_name="track.gpx",
                created_at=now_utc(),
            )
        )
        await session.flush()
        await session.delete(workout)
        await session.flush()
        remaining = await session.execute(
            select(WorkoutTrackORM).where(WorkoutTrackORM.workout_id == workout.id)
        )
        assert remaining.scalar_one_or_none() is None
        await session.rollback()
