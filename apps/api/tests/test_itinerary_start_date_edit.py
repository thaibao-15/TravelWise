"""Unit & API tests for editing the calendar start date of a TravelWise itinerary."""

from datetime import date, time
import json
import unittest

from fastapi.testclient import TestClient
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, col, create_engine, select

import app.models  # noqa: F401 - register all SQLModel tables
from app.api.deps import get_session
from app.api.routes.rag import get_planning_signals
from app.main import app as fastapi_app
from app.models.ai_context import AIContext
from app.models.conversation import Conversation
from app.models.itinerary_activity import ItineraryActivity
from app.models.itinerary_day import ItineraryDay
from app.models.trip import Trip
from app.models.trip_preference import TripPreference
from app.schemas.trip_planning import TripPlanningContext
from app.services.itinerary_tools import ItineraryToolExecutor


class TestItineraryStartDateParsing(unittest.TestCase):
    """Verify Vietnamese & ISO date parsing and intent classification helpers."""

    def test_parse_vietnamese_and_iso_dates(self) -> None:
        ref = date(2026, 12, 7)

        self.assertEqual(
            ItineraryToolExecutor.parse_vietnamese_date("ngày 30 tháng 12", reference_date=ref),
            date(2026, 12, 30),
        )
        self.assertEqual(
            ItineraryToolExecutor.parse_vietnamese_date("30/12", reference_date=ref),
            date(2026, 12, 30),
        )
        self.assertEqual(
            ItineraryToolExecutor.parse_vietnamese_date("30-12-2026", reference_date=ref),
            date(2026, 12, 30),
        )
        self.assertEqual(
            ItineraryToolExecutor.parse_vietnamese_date("2026-12-30", reference_date=ref),
            date(2026, 12, 30),
        )
        self.assertEqual(
            ItineraryToolExecutor.parse_vietnamese_date("mùng 5 tháng 1", reference_date=ref),
            date(2027, 1, 5),
        )
        self.assertEqual(
            ItineraryToolExecutor.parse_vietnamese_date("ngày mai", reference_date=ref),
            date(2026, 12, 8),
        )

        # Invalid calendar dates & itinerary day numbers must NOT parse as calendar dates
        self.assertIsNone(
            ItineraryToolExecutor.parse_vietnamese_date("ngày 30 tháng 2", reference_date=ref)
        )
        self.assertIsNone(
            ItineraryToolExecutor.parse_vietnamese_date("ngày 2", reference_date=ref)
        )

    def test_extract_start_date_and_pure_intent_detection(self) -> None:
        ref = date(2026, 12, 7)

        self.assertEqual(
            ItineraryToolExecutor.extract_start_date_from_prompt(
                "sửa ngày bắt đầu lịch trình sang ngày 30 tháng 12",
                reference_date=ref,
            ),
            date(2026, 12, 30),
        )
        self.assertIsNone(
            ItineraryToolExecutor.extract_start_date_from_prompt(
                "ngày 2 thêm quán cà phê Trình",
                reference_date=ref,
            )
        )

        self.assertTrue(
            ItineraryToolExecutor.is_pure_start_date_edit(
                "sửa ngày bắt đầu lịch trình sang ngày 30 tháng 12",
                reference_date=ref,
            )
        )
        self.assertTrue(
            ItineraryToolExecutor.is_pure_start_date_edit(
                "đổi ngày bắt đầu thành 30/12",
                reference_date=ref,
            )
        )
        self.assertTrue(
            ItineraryToolExecutor.is_pure_start_date_edit(
                "khởi hành ngày 30 tháng 12",
                reference_date=ref,
            )
        )
        self.assertFalse(
            ItineraryToolExecutor.is_pure_start_date_edit(
                "đổi ngày bắt đầu sang 30/12 và dậy lúc 9 giờ",
                reference_date=ref,
            )
        )
        self.assertFalse(
            ItineraryToolExecutor.is_pure_start_date_edit(
                "tạo lịch trình 3 ngày bắt đầu 30/12",
                reference_date=ref,
            )
        )

    def test_rag_planning_signals_trigger_edit_on_start_date_change(self) -> None:
        ctx = TripPlanningContext()
        ctx.planning_state.is_ready_to_generate = True
        ctx.trip.destination.city = "Đà Nẵng"

        _, _, action1 = get_planning_signals(
            "sửa ngày bắt đầu lịch trình sang ngày 30 tháng 12",
            ctx,
        )
        _, _, action2 = get_planning_signals(
            "khởi hành ngày 30 tháng 12",
            ctx,
        )
        self.assertEqual(action1, "TRIGGER_EDIT")
        self.assertEqual(action2, "TRIGGER_EDIT")


class TestItineraryStartDateEndpoints(unittest.TestCase):
    """API endpoint tests against an isolated in-memory SQLite database."""

    def setUp(self) -> None:
        self.sqlite_engine = create_engine(
            "sqlite://",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        SQLModel.metadata.create_all(self.sqlite_engine)

        def override_get_session():
            with Session(self.sqlite_engine) as session:
                yield session

        fastapi_app.dependency_overrides[get_session] = override_get_session
        self.client = TestClient(fastapi_app)

        with Session(self.sqlite_engine) as session:
            conv = Conversation(title="Lịch trình Đà Nẵng")
            session.add(conv)
            session.commit()
            session.refresh(conv)
            assert conv.id is not None
            self.conversation_id = conv.id

            trip = Trip(
                conversation_id=self.conversation_id,
                name="Lịch trình khám phá Đà Nẵng",
                destination_city="Đà Nẵng",
                destination_country="Việt Nam",
                status="CONFIRMED",
                start_date=date(2026, 12, 10),
                end_date=date(2026, 12, 12),
            )
            session.add(trip)
            session.commit()
            session.refresh(trip)
            assert trip.id is not None
            self.trip_id = trip.id

            for idx, offset in enumerate((0, 1, 2), start=1):
                day = ItineraryDay(
                    trip_id=self.trip_id,
                    day_number=idx,
                    date=date(2026, 12, 10 + offset),
                    title=f"Ngày {idx}",
                )
                session.add(day)
                session.commit()
                session.refresh(day)
                assert day.id is not None
                act = ItineraryActivity(
                    itinerary_day_id=day.id,
                    activity_type="VISIT",
                    title=f"Hoạt động ngày {idx}",
                    start_time=time(9, 0),
                    end_time=time(10, 30),
                    duration_minutes=90,
                    order_index=1,
                )
                session.add(act)

            ctx = TripPlanningContext()
            ctx.trip.trip_id = self.trip_id
            ctx.trip.conversation_id = self.conversation_id
            ctx.trip.destination.city = "Đà Nẵng"
            ctx.trip.dates.start_date = "2026-12-10"
            ctx.trip.dates.end_date = "2026-12-12"
            ctx.trip.dates.duration_days = 3

            pref = TripPreference(
                trip_id=self.trip_id,
                duration_days=3,
                raw_context_snapshot=json.dumps(ctx.model_dump(mode="json"), ensure_ascii=False),
            )
            ai_ctx = AIContext(
                conversation_id=self.conversation_id,
                summary=json.dumps(ctx.model_dump(mode="json"), ensure_ascii=False),
            )
            session.add(pref)
            session.add(ai_ctx)
            session.commit()

    def tearDown(self) -> None:
        fastapi_app.dependency_overrides.clear()
        self.sqlite_engine.dispose()

    def test_edit_itinerary_endpoint_updates_start_date_and_all_days(self) -> None:
        expected_start = ItineraryToolExecutor.parse_vietnamese_date("ngày 30 tháng 12")
        assert expected_start is not None
        expected_dates = [
            date.fromordinal(expected_start.toordinal() + offset).isoformat()
            for offset in range(3)
        ]

        res = self.client.post(
            f"/api/v1/trips/{self.trip_id}/itinerary/edit",
            json={
                "change_prompt": "sửa ngày bắt đầu lịch trình sang ngày 30 tháng 12",
                "conversation_id": self.conversation_id,
                "target_day": 1,
                "allow_overwrite": True,
            },
        )
        self.assertEqual(res.status_code, 200, res.text)
        body = res.json()
        self.assertEqual(body["status"], "EDITED")
        itin = body["itinerary"]
        self.assertEqual(itin["status"], "CONFIRMED")
        self.assertEqual(itin["start_date"], expected_dates[0])
        self.assertEqual(itin["end_date"], expected_dates[-1])
        self.assertEqual([d["date"] for d in itin["days"]], expected_dates)
        self.assertEqual(
            [d["activities"][0]["title"] for d in itin["days"]],
            ["Hoạt động ngày 1", "Hoạt động ngày 2", "Hoạt động ngày 3"],
        )

        with Session(self.sqlite_engine) as session:
            pref = session.exec(
                select(TripPreference).where(TripPreference.trip_id == self.trip_id)
            ).first()
            assert pref is not None and pref.raw_context_snapshot is not None
            snap = json.loads(pref.raw_context_snapshot)
            self.assertEqual(snap["trip"]["dates"]["start_date"], expected_dates[0])
            self.assertEqual(snap["trip"]["dates"]["end_date"], expected_dates[-1])

    def test_patch_trip_endpoint_syncs_all_itinerary_day_dates(self) -> None:
        res = self.client.patch(
            f"/api/v1/trips/{self.trip_id}",
            json={"start_date": "2026-12-30"},
        )
        self.assertEqual(res.status_code, 200, res.text)
        data = res.json()
        self.assertEqual(data["start_date"], "2026-12-30")
        self.assertEqual(data["end_date"], "2027-01-01")

        with Session(self.sqlite_engine) as session:
            days = session.exec(
                select(ItineraryDay)
                .where(ItineraryDay.trip_id == self.trip_id)
                .order_by(col(ItineraryDay.day_number))
            ).all()
            self.assertEqual(
                [d.date.isoformat() if d.date else None for d in days],
                ["2026-12-30", "2026-12-31", "2027-01-01"],
            )


if __name__ == "__main__":
    unittest.main()
