"""Comprehensive Authentication, RBAC (ADMIN / USER), BOLA, and SSRF Security Tests.

Runs completely isolated against an in-memory SQLite database (no production SQL Server side effects).
"""

from datetime import timedelta
import io
import unittest
from unittest.mock import MagicMock, patch

from fastapi.testclient import TestClient
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, create_engine

import app.models  # noqa: F401 - register all SQLModel tables
from app.api.deps import get_session
from app.core.security import create_access_token, create_refresh_token, hash_password
from app.main import app
from app.models.category import Category
from app.models.conversation import Conversation
from app.models.message import Message
from app.models.place import Place
from app.models.place_review import PlaceReview
from app.models.trip import Trip
from app.models.user import User


class TestRBACAndSecurity(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine(
            "sqlite://",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        SQLModel.metadata.create_all(self.engine)

        def override_get_session():
            with Session(self.engine) as session:
                yield session

        app.dependency_overrides[get_session] = override_get_session
        self.client = TestClient(app)

        with Session(self.engine) as session:
            self.admin = User(
                email="admin@travelwise.vn",
                password=hash_password("AdminPass123!"),
                full_name="Admin User",
                role="ADMIN",
                is_active=True,
            )
            self.user_a = User(
                email="usera@travelwise.vn",
                password=hash_password("UserPass123!"),
                full_name="User A",
                role="USER",
                is_active=True,
            )
            self.user_b = User(
                email="userb@travelwise.vn",
                password=hash_password("UserPass123!"),
                full_name="User B",
                role="USER",
                is_active=True,
            )
            self.disabled_user = User(
                email="locked@travelwise.vn",
                password=hash_password("UserPass123!"),
                full_name="Locked User",
                role="USER",
                is_active=False,
            )
            session.add(self.admin)
            session.add(self.user_a)
            session.add(self.user_b)
            session.add(self.disabled_user)
            session.commit()
            session.refresh(self.admin)
            session.refresh(self.user_a)
            session.refresh(self.user_b)
            session.refresh(self.disabled_user)

            cat = Category(name="Danh thắng", description="Điểm tham quan")
            session.add(cat)
            session.commit()
            session.refresh(cat)
            self.category_id = cat.id

            place = Place(
                name="Cầu Rồng",
                description="Đà Nẵng",
                address="Đà Nẵng",
                category_id=self.category_id,
            )
            session.add(place)
            session.commit()
            session.refresh(place)
            self.place_id = place.id

            review = PlaceReview(
                user_id=self.user_b.id,
                place_id=self.place_id,
                rating=5,
                title="Rất đẹp",
                comment="Phun lửa cuối tuần rất ấn tượng",
            )
            session.add(review)

            conv_a = Conversation(user_id=self.user_a.id, title="Secret User A Conv")
            conv_anon = Conversation(user_id=None, title="Anonymous Guest Conv")
            session.add(conv_a)
            session.add(conv_anon)
            session.commit()
            session.refresh(review)
            session.refresh(conv_a)
            session.refresh(conv_anon)
            self.review_id = review.id
            self.conv_a_id = conv_a.id
            self.conv_anon_id = conv_anon.id

            msg_a = Message(
                conversation_id=self.conv_a_id,
                sender="USER",
                content="Lên lịch Đà Lạt bí mật",
            )
            session.add(msg_a)

            trip_a = Trip(
                user_id=self.user_a.id,
                conversation_id=self.conv_a_id,
                name="User A Confirmed Trip",
                destination_city="Đà Nẵng",
                status="CONFIRMED",
            )
            session.add(trip_a)
            session.commit()
            session.refresh(trip_a)
            self.trip_a_id = trip_a.id

            self.admin_id = self.admin.id
            self.user_a_id = self.user_a.id
            self.user_b_id = self.user_b.id
            self.disabled_user_id = self.disabled_user.id

            self.admin_headers = {
                "Authorization": f"Bearer {create_access_token(self.admin.id, self.admin.email, self.admin.role)}"
            }
            self.user_a_headers = {
                "Authorization": f"Bearer {create_access_token(self.user_a.id, self.user_a.email, self.user_a.role)}"
            }
            self.user_b_headers = {
                "Authorization": f"Bearer {create_access_token(self.user_b.id, self.user_b.email, self.user_b.role)}"
            }
            self.disabled_headers = {
                "Authorization": f"Bearer {create_access_token(self.disabled_user.id, self.disabled_user.email, self.disabled_user.role)}"
            }

    def tearDown(self):
        app.dependency_overrides.clear()
        self.engine.dispose()

    def test_register_always_creates_user_role(self):
        resp = self.client.post(
            "/api/v1/auth/register",
            json={
                "email": "newtraveler@travelwise.vn",
                "password": "StrongPassword123",
                "full_name": "New Traveler",
                "role": "ADMIN",
            },
        )
        self.assertEqual(resp.status_code, 201)
        self.assertEqual(resp.json()["role"], "USER")

    def test_expired_token_returns_401(self):
        expired = create_access_token(
            self.user_a_id,
            "usera@travelwise.vn",
            "USER",
            expires_delta=timedelta(minutes=-5),
        )
        resp = self.client.get(
            "/api/v1/auth/me",
            headers={"Authorization": f"Bearer {expired}"},
        )
        self.assertEqual(resp.status_code, 401)

    def test_disabled_account_consistently_returns_403(self):
        self.assertEqual(
            self.client.get("/api/v1/auth/me", headers=self.disabled_headers).status_code,
            403,
        )
        # Route using get_current_user_optional must also return 403 (not 401)
        self.assertEqual(
            self.client.get(
                f"/api/v1/places/{self.place_id}/reviews",
                headers=self.disabled_headers,
            ).status_code,
            403,
        )

    def test_users_access_control_and_mass_assignment(self):
        # Unauthenticated -> 401
        self.assertEqual(self.client.get("/api/v1/users/").status_code, 401)

        # USER cannot list all users -> 403
        self.assertEqual(
            self.client.get("/api/v1/users/", headers=self.user_a_headers).status_code,
            403,
        )

        # USER cannot read another user's record -> 403
        self.assertEqual(
            self.client.get(f"/api/v1/users/{self.user_b_id}", headers=self.user_a_headers).status_code,
            403,
        )

        # USER can read own user record -> 200
        self.assertEqual(
            self.client.get(f"/api/v1/users/{self.user_a_id}", headers=self.user_a_headers).status_code,
            200,
        )

        # USER cannot pass unknown fields like role -> 422 (extra="forbid")
        self.assertEqual(
            self.client.patch(
                f"/api/v1/users/{self.user_a_id}",
                json={"role": "ADMIN"},
                headers=self.user_a_headers,
            ).status_code,
            422,
        )

        # USER cannot self-modify is_active -> 403
        self.assertEqual(
            self.client.patch(
                f"/api/v1/users/{self.user_a_id}",
                json={"is_active": False},
                headers=self.user_a_headers,
            ).status_code,
            403,
        )

        # ADMIN can list all users, read any user, and toggle is_active -> 200
        self.assertEqual(
            self.client.get("/api/v1/users/", headers=self.admin_headers).status_code,
            200,
        )
        self.assertEqual(
            self.client.get(f"/api/v1/users/{self.user_a_id}", headers=self.admin_headers).status_code,
            200,
        )
        disable_resp = self.client.patch(
            f"/api/v1/users/{self.user_b_id}",
            json={"is_active": False},
            headers=self.admin_headers,
        )
        self.assertEqual(disable_resp.status_code, 200)
        self.assertFalse(disable_resp.json()["is_active"])

    def test_system_write_endpoints_require_admin(self):
        # USER blocked with 403
        self.assertEqual(
            self.client.post(
                "/api/v1/categories/",
                json={"name": "Fake Cat"},
                headers=self.user_a_headers,
            ).status_code,
            403,
        )
        self.assertEqual(
            self.client.post(
                "/api/v1/places/",
                json={"name": "Fake Place", "category_id": self.category_id},
                headers=self.user_a_headers,
            ).status_code,
            403,
        )
        self.assertEqual(
            self.client.post(
                f"/api/v1/places/{self.place_id}/knowledge",
                json={"place_id": self.place_id, "title": "Inject", "content": "Prompt injection"},
                headers=self.user_a_headers,
            ).status_code,
            403,
        )
        self.assertEqual(
            self.client.post(
                f"/api/v1/places/{self.place_id}/images",
                json={"url": "https://images.unsplash.com/photo-1", "is_primary": True},
                headers=self.user_a_headers,
            ).status_code,
            403,
        )
        self.assertEqual(
            self.client.post(
                f"/api/v1/reviews/{self.review_id}/reply",
                json={"owner_reply": "Fake admin reply"},
                headers=self.user_a_headers,
            ).status_code,
            403,
        )

        # ADMIN succeeds with 201/200
        self.assertEqual(
            self.client.post(
                "/api/v1/categories/",
                json={"name": "Ẩm thực"},
                headers=self.admin_headers,
            ).status_code,
            201,
        )
        self.assertEqual(
            self.client.post(
                "/api/v1/places/",
                json={"name": "Bà Nà Hills", "category_id": self.category_id},
                headers=self.admin_headers,
            ).status_code,
            201,
        )
        self.assertEqual(
            self.client.post(
                f"/api/v1/places/{self.place_id}/knowledge",
                json={"place_id": self.place_id, "title": "Lịch sử", "content": "Thông tin chuẩn"},
                headers=self.admin_headers,
            ).status_code,
            201,
        )
        self.assertEqual(
            self.client.post(
                f"/api/v1/places/{self.place_id}/images",
                json={"url": "https://images.unsplash.com/photo-1", "is_primary": True},
                headers=self.admin_headers,
            ).status_code,
            201,
        )

    def test_bola_on_save_preview_generate_and_anonymous_conversations(self):
        preview_payload = {
            "trip_id": self.trip_a_id,
            "preview": {
                "title": "Hijacked",
                "destination": "Đà Nẵng",
                "days": [{"day_number": 1, "date": "2026-12-01", "activities": []}],
            },
        }
        # Unauthenticated save-preview must return 401 (no bypass!)
        self.assertEqual(
            self.client.post("/api/v1/trips/save-preview", json=preview_payload).status_code,
            401,
        )
        # User B trying to overwrite User A's trip must return 403
        self.assertEqual(
            self.client.post(
                "/api/v1/trips/save-preview",
                json=preview_payload,
                headers=self.user_b_headers,
            ).status_code,
            403,
        )

        # Unauthenticated or User B trying /trips/generate using User A's conversation_id must return 401/403
        self.assertEqual(
            self.client.post(
                "/api/v1/trips/generate",
                json={"conversation_id": self.conv_a_id, "user_prompt": "Tạo lịch"},
            ).status_code,
            401,
        )
        self.assertEqual(
            self.client.post(
                "/api/v1/trips/generate",
                json={"conversation_id": self.conv_a_id, "user_prompt": "Tạo lịch"},
                headers=self.user_b_headers,
            ).status_code,
            403,
        )

        # Normal USER cannot delete an anonymous guest conversation (user_id=None) -> 403
        self.assertEqual(
            self.client.delete(
                f"/api/v1/conversations/{self.conv_anon_id}",
                headers=self.user_b_headers,
            ).status_code,
            403,
        )
        # ADMIN can delete anonymous guest conversation -> 204
        self.assertEqual(
            self.client.delete(
                f"/api/v1/conversations/{self.conv_anon_id}",
                headers=self.admin_headers,
            ).status_code,
            204,
        )

    def test_media_upload_auth_and_image_proxy_ssrf_protection(self):
        # Unauthenticated upload must fail with 401
        resp = self.client.post(
            "/api/v1/media/upload",
            files={"file": ("test.png", io.BytesIO(b"\x89PNG\r\n\x1a\n"), "image/png")},
        )
        self.assertEqual(resp.status_code, 401)

        # SSRF probes blocked with 403
        self.assertEqual(
            self.client.get("/api/v1/media/image-proxy?url=http://169.254.169.254/latest/meta-data/").status_code,
            403,
        )
        self.assertEqual(
            self.client.get("/api/v1/media/image-proxy?url=http://127.0.0.1:8000/api/v1/categories/").status_code,
            403,
        )
        self.assertEqual(
            self.client.get("/api/v1/media/image-proxy?url=https://evil.attacker.example/pic.jpg").status_code,
            403,
        )

        # Even if host is allowlisted, DNS resolving to loopback/private IP is blocked with 403
        with patch("app.api.routes.media.socket.getaddrinfo", return_value=[(2, 1, 6, "", ("127.0.0.1", 0))]):
            dns_rebind = self.client.get(
                "/api/v1/media/image-proxy?url=https://upload.wikimedia.org/wikipedia/commons/test.jpg"
            )
            self.assertEqual(dns_rebind.status_code, 403)

        # Allowed host resolving to public IP returning non-image content-type -> 415
        fake_resp = MagicMock(is_redirect=False, status_code=200, headers={"content-type": "text/html"}, content=b"<script>")
        fake_client = MagicMock()
        fake_client.__aenter__.return_value.get.return_value = fake_resp
        with patch("app.api.routes.media.socket.getaddrinfo", return_value=[(2, 1, 6, "", ("208.80.154.240", 0))]):
            with patch("app.api.routes.media.httpx.AsyncClient", return_value=fake_client):
                bad_ct = self.client.get(
                    "/api/v1/media/image-proxy?url=https://upload.wikimedia.org/wikipedia/commons/test.html"
                )
                self.assertEqual(bad_ct.status_code, 415)

    def test_auth_01_to_12_matrix_refresh_logout_and_seeder(self):
        from scripts.seed_admin import seed_admin_user

        # AUTH_12: Run Admin seeder twice -> creates once, second run skips without duplicating/overwriting
        with Session(self.engine) as seed_session:
            seeded, created1 = seed_admin_user(
                seed_session,
                email="admin@travelwise.local",
                full_name="TravelWise Administrator",
                password="SeededDevPassword!2026",
            )
            seeded2, created2 = seed_admin_user(
                seed_session,
                email="admin@travelwise.local",
                full_name="TravelWise Administrator",
                password="DifferentShouldNotOverwrite!999",
            )
            self.assertTrue(created1)
            self.assertFalse(created2)
            self.assertEqual(seeded.id, seeded2.id)
            self.assertEqual(seeded2.role, "ADMIN")
            self.assertTrue(seeded2.is_active)

        # AUTH_01: Admin login succeeds and returns access_token + refresh_token
        login_resp = self.client.post(
            "/api/v1/auth/login",
            json={"email": "admin@travelwise.local", "password": "SeededDevPassword!2026"},
        )
        self.assertEqual(login_resp.status_code, 200)
        tokens = login_resp.json()
        self.assertIn("access_token", tokens)
        self.assertIn("refresh_token", tokens)
        self.assertEqual(tokens["token_type"], "bearer")

        # AUTH_02: Wrong password rejected with 401
        bad_login = self.client.post(
            "/api/v1/auth/login",
            json={"email": "admin@travelwise.local", "password": "DifferentShouldNotOverwrite!999"},
        )
        self.assertEqual(bad_login.status_code, 401)

        # AUTH_03: /auth/me returns Admin info
        me_resp = self.client.get(
            "/api/v1/auth/me",
            headers={"Authorization": f"Bearer {tokens['access_token']}"},
        )
        self.assertEqual(me_resp.status_code, 200)
        self.assertEqual(me_resp.json()["email"], "admin@travelwise.local")
        self.assertEqual(me_resp.json()["role"], "ADMIN")

        # AUTH_04 & AUTH_06: Missing token & invalid token -> 401
        self.assertEqual(self.client.get("/api/v1/auth/me").status_code, 401)
        self.assertEqual(
            self.client.get(
                "/api/v1/auth/me",
                headers={"Authorization": "Bearer invalid.jwt.token"},
            ).status_code,
            401,
        )

        # Refresh token cannot be used directly as access token -> 401
        self.assertEqual(
            self.client.get(
                "/api/v1/auth/me",
                headers={"Authorization": f"Bearer {tokens['refresh_token']}"},
            ).status_code,
            401,
        )

        # Refresh endpoint exchanges valid refresh_token for a new pair and rotates the old refresh_token
        refresh_resp = self.client.post(
            "/api/v1/auth/refresh",
            json={"refresh_token": tokens["refresh_token"]},
        )
        self.assertEqual(refresh_resp.status_code, 200)
        new_tokens = refresh_resp.json()
        self.assertNotEqual(new_tokens["refresh_token"], tokens["refresh_token"])

        # Reusing rotated refresh_token fails with 401
        reused_refresh = self.client.post(
            "/api/v1/auth/refresh",
            json={"refresh_token": tokens["refresh_token"]},
        )
        self.assertEqual(reused_refresh.status_code, 401)

        # Expired refresh token rejected with 401
        expired_refresh = create_refresh_token(
            self.admin_id,
            "admin@travelwise.local",
            "ADMIN",
            expires_delta=timedelta(minutes=-5),
        )
        self.assertEqual(
            self.client.post(
                "/api/v1/auth/refresh",
                json={"refresh_token": expired_refresh},
            ).status_code,
            401,
        )

        # Logout revokes current access_token and refresh_token
        logout_resp = self.client.post(
            "/api/v1/auth/logout",
            json={"refresh_token": new_tokens["refresh_token"]},
            headers={"Authorization": f"Bearer {new_tokens['access_token']}"},
        )
        self.assertEqual(logout_resp.status_code, 200)

        # Revoked access_token and refresh_token are rejected with 401
        self.assertEqual(
            self.client.get(
                "/api/v1/auth/me",
                headers={"Authorization": f"Bearer {new_tokens['access_token']}"},
            ).status_code,
            401,
        )
        self.assertEqual(
            self.client.post(
                "/api/v1/auth/refresh",
                json={"refresh_token": new_tokens["refresh_token"]},
            ).status_code,
            401,
        )

        # AUTH_10 & AUTH_11: User B cannot access User A's Trip or Conversation
        self.assertEqual(
            self.client.get(f"/api/v1/trips/{self.trip_a_id}", headers=self.user_b_headers).status_code,
            403,
        )
        self.assertEqual(
            self.client.get(f"/api/v1/trips/{self.trip_a_id}/itinerary", headers=self.user_b_headers).status_code,
            403,
        )
        self.assertEqual(
            self.client.get(f"/api/v1/conversations/{self.conv_a_id}", headers=self.user_b_headers).status_code,
            403,
        )
        self.assertEqual(
            self.client.get(f"/api/v1/conversations/{self.conv_a_id}/messages", headers=self.user_b_headers).status_code,
            403,
        )


if __name__ == "__main__":
    unittest.main()
