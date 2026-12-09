from __future__ import annotations

import base64
import hashlib
import hmac
import logging
import sqlite3
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from html import escape
from pathlib import Path
from secrets import token_bytes, token_urlsafe
from urllib.parse import quote
from typing import Iterator

import httpx
import jwt
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from google.auth import exceptions as google_auth_exceptions
from google.auth.transport import requests as google_requests
from google.oauth2 import id_token as google_id_token

from backend.app.core.config import Settings, get_settings
from backend.app.models.auth import UserResponse


logger = logging.getLogger(__name__)


@dataclass(slots=True)
class AuthenticatedUser:
    id: int
    name: str
    email: str
    role: str = "user"


class AuthService:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.db_path = Path(settings.auth_db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._dummy_password_hash = _hash_password(token_urlsafe(32))
        self._init_db()

    def signup(self, name: str, email: str, password: str) -> tuple[str, UserResponse]:
        normalized_email = email.strip().lower()
        hashed_password = _hash_password(password)
        with self._connect() as connection:
            existing = connection.execute("SELECT id FROM users WHERE email = ?", (normalized_email,)).fetchone()
            if existing:
                raise HTTPException(status_code=409, detail="An account with this email already exists.")
            cursor = connection.execute(
                "INSERT INTO users (name, email, password_hash, created_at) VALUES (?, ?, ?, ?)",
                (name.strip(), normalized_email, hashed_password, datetime.now(UTC).isoformat()),
            )
            user_id = cursor.lastrowid
        user = UserResponse(id=user_id, name=name.strip(), email=normalized_email)
        return self._create_access_token(user), user

    def login(self, email: str, password: str) -> tuple[str, UserResponse]:
        normalized_email = email.strip().lower()
        with self._connect() as connection:
            row = connection.execute(
                "SELECT id, name, email, password_hash, role, blocked_at FROM users WHERE email = ?",
                (normalized_email,),
            ).fetchone()
        if row is None or not _verify_password(password, row["password_hash"]):
            raise HTTPException(status_code=401, detail="Invalid email or password.")
        if row["role"] == "admin":
            raise HTTPException(status_code=403, detail="Use the separate admin login for this account.")

        user = UserResponse(id=row["id"], name=row["name"], email=row["email"])
        return self._create_access_token(user), user

    def login_with_google(self, credential: str) -> tuple[str, UserResponse]:
        if not self.settings.google_client_id:
            raise HTTPException(status_code=503, detail="Google login is not configured.")

        try:
            claims = google_id_token.verify_oauth2_token(
                credential,
                google_requests.Request(),
                self.settings.google_client_id,
            )
        except (ValueError, google_auth_exceptions.GoogleAuthError) as exc:
            raise HTTPException(status_code=401, detail="Google sign-in could not be verified.") from exc

        issuer = str(claims.get("iss") or "")
        subject = str(claims.get("sub") or "").strip()
        email = str(claims.get("email") or "").strip().lower()
        email_verified = claims.get("email_verified") is True or str(claims.get("email_verified")).lower() == "true"
        if issuer not in {"accounts.google.com", "https://accounts.google.com"} or not subject or not email or not email_verified:
            raise HTTPException(status_code=401, detail="Google account identity is incomplete or unverified.")

        name = str(claims.get("name") or email.split("@", 1)[0]).strip()[:120]
        avatar_url = str(claims.get("picture") or "").strip()[:1000]
        with self._connect() as connection:
            row = connection.execute(
                "SELECT id, name, email, google_sub FROM users WHERE google_sub = ?",
                (subject,),
            ).fetchone()
            if row is None:
                row = connection.execute(
                    "SELECT id, name, email, google_sub, role, blocked_at FROM users WHERE email = ?",
                    (email,),
                ).fetchone()

                if row is not None:
                    if row["role"] == "admin" or row["blocked_at"]:
                        raise HTTPException(403, "This account cannot use Google sign-in. Contact support.")
                    if row["google_sub"] and row["google_sub"] != subject:
                        raise HTTPException(status_code=409, detail="This email is linked to a different Google account.")
                    google_is_authoritative = email.endswith("@gmail.com") or bool(claims.get("hd"))
                    if not google_is_authoritative:
                        raise HTTPException(
                            status_code=409,
                            detail="Log in with your password first before linking this Google account.",
                        )
                    connection.execute(
                        "UPDATE users SET google_sub = ?, avatar_url = ? WHERE id = ?",
                        (subject, avatar_url, row["id"]),
                    )
                else:
                    cursor = connection.execute(
                        """
                        INSERT INTO users (name, email, password_hash, created_at, google_sub, avatar_url)
                        VALUES (?, ?, ?, ?, ?, ?)
                        """,
                        (name, email, "google_oauth_only", datetime.now(UTC).isoformat(), subject, avatar_url),
                    )
                    row = connection.execute(
                        "SELECT id, name, email, google_sub FROM users WHERE id = ?",
                        (cursor.lastrowid,),
                    ).fetchone()

        user = UserResponse(id=row["id"], name=row["name"], email=row["email"])
        return self._create_access_token(user), user

    def request_password_reset(self, email: str) -> None:
        normalized_email = email.strip().lower()
        now = datetime.now(UTC)
        with self._connect() as connection:
            row = connection.execute("SELECT id, name, email, role, blocked_at FROM users WHERE email = ?", (normalized_email,)).fetchone()
            if row is None or row["role"] == "admin" or row["blocked_at"]:
                return

            recent = connection.execute(
                "SELECT created_at FROM password_reset_tokens WHERE user_id = ? ORDER BY id DESC LIMIT 1",
                (row["id"],),
            ).fetchone()
            if recent is not None:
                try:
                    created_at = datetime.fromisoformat(recent["created_at"])
                    if now - created_at < timedelta(seconds=60):
                        return
                except ValueError:
                    pass

            raw_token = token_urlsafe(32)
            token_hash = _hash_reset_token(raw_token)
            expires_at = now + timedelta(minutes=self.settings.password_reset_ttl_minutes)
            connection.execute(
                """
                INSERT INTO password_reset_tokens (user_id, token_hash, expires_at, created_at)
                VALUES (?, ?, ?, ?)
                """,
                (row["id"], token_hash, expires_at.isoformat(), now.isoformat()),
            )

        reset_url = f"{self.settings.frontend_url}/?reset_token={quote(raw_token)}"
        self._send_password_reset_email(row["email"], row["name"], reset_url)

    def reset_password(self, raw_token: str, new_password: str) -> None:
        token_hash = _hash_reset_token(raw_token)
        now = datetime.now(UTC)
        with self._connect() as connection:
            row = connection.execute(
                """
                SELECT id, user_id, expires_at, used_at
                FROM password_reset_tokens
                WHERE token_hash = ?
                """,
                (token_hash,),
            ).fetchone()
            if row is None or row["used_at"]:
                raise HTTPException(status_code=400, detail="This password reset link is invalid or has already been used.")
            account = connection.execute("SELECT role,blocked_at FROM users WHERE id=?", (row["user_id"],)).fetchone()
            if not account or account["role"] == "admin" or account["blocked_at"]:
                raise HTTPException(400, "This account cannot use this password reset link.")
            try:
                expires_at = datetime.fromisoformat(row["expires_at"])
            except ValueError as exc:
                raise HTTPException(status_code=400, detail="This password reset link is invalid.") from exc
            if expires_at <= now:
                raise HTTPException(status_code=400, detail="This password reset link has expired.")

            connection.execute(
                "UPDATE users SET password_hash = ?, token_version = token_version + 1 WHERE id = ?",
                (_hash_password(new_password), row["user_id"]),
            )
            connection.execute(
                "UPDATE password_reset_tokens SET used_at = ? WHERE user_id = ? AND used_at IS NULL",
                (now.isoformat(), row["user_id"]),
            )

    def _send_password_reset_email(self, email: str, name: str, reset_url: str) -> None:
        api_key = (self.settings.resend_api_key or "").strip()
        if self.settings.email_provider != "resend" or not api_key or api_key == "your-key":
            logger.warning("Password reset email was not sent because Resend is not fully configured.")
            return

        payload = {
            "from": self.settings.email_from,
            "to": [email],
            "subject": "Reset your AI Tech Hub password",
            "html": (
                f"<p>Hello {escape(name)},</p>"
                "<p>Use the link below to reset your AI Tech Hub password. "
                f"It expires in {self.settings.password_reset_ttl_minutes} minutes.</p>"
                f'<p><a href="{escape(reset_url, quote=True)}">Reset password</a></p>'
                "<p>If you did not request this, you can ignore this email.</p>"
            ),
        }
        try:
            response = httpx.post(
                "https://api.resend.com/emails",
                headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
                json=payload,
                timeout=10.0,
            )
            response.raise_for_status()
        except httpx.HTTPError as exc:
            logger.error("Password reset email delivery failed: %s", exc)

    def get_user_from_token(self, token: str) -> AuthenticatedUser:
        return self._get_session(token, "user")

    def get_admin_from_token(self, token: str) -> AuthenticatedUser:
        return self._get_session(token, "admin")

    def _get_session(self, token: str, session_type: str) -> AuthenticatedUser:
        try:
            payload = jwt.decode(token, self.settings.jwt_secret_key, algorithms=["HS256"])
        except jwt.InvalidTokenError as exc:
            raise HTTPException(status_code=401, detail="Invalid or expired session. Please log in again.") from exc

        user_id = payload.get("sub")
        if not isinstance(user_id, str) or not user_id.isdigit():
            raise HTTPException(status_code=401, detail="Invalid session token.")
        if payload.get("session_type", "user") != session_type:
            raise HTTPException(status_code=403, detail="This session cannot access this area.")

        with self._connect() as connection:
            row = connection.execute(
                "SELECT id, name, email, token_version, role, blocked_at FROM users WHERE id = ?",
                (int(user_id),),
            ).fetchone()
        if row is None:
            raise HTTPException(status_code=401, detail="User account no longer exists.")
        if row["blocked_at"]:
            raise HTTPException(status_code=403, detail="Your account has been blocked. Contact support.")
        if row["role"] != session_type:
            raise HTTPException(status_code=403, detail="This account cannot access this area.")
        if int(payload.get("ver", 0)) != int(row["token_version"] or 0):
            raise HTTPException(status_code=401, detail="This session is no longer valid. Please log in again.")

        return AuthenticatedUser(id=row["id"], name=row["name"], email=row["email"], role=row["role"])

    def _create_access_token(self, user: UserResponse, session_type: str = "user") -> str:
        expiry = min(self.settings.jwt_expiry_minutes, 60) if session_type == "admin" else self.settings.jwt_expiry_minutes
        expire_at = datetime.now(UTC) + timedelta(minutes=expiry)
        with self._connect() as connection:
            row = connection.execute("SELECT token_version, role, blocked_at FROM users WHERE id = ?", (user.id,)).fetchone()
        if row is None or row["role"] != session_type:
            raise HTTPException(403, "Use the separate admin login for administrator accounts.")
        if row["blocked_at"]:
            raise HTTPException(403, "Your account has been blocked. Contact support.")
        token_version = int(row["token_version"] or 0) if row else 0
        payload = {
            "sub": str(user.id),
            "email": user.email,
            "name": user.name,
            "ver": token_version,
            "exp": expire_at,
            "session_type": session_type,
        }
        return jwt.encode(payload, self.settings.jwt_secret_key, algorithm="HS256")

    def provision_admin(self, name: str, email: str, password: str) -> None:
        """Only invoked by the server-side provisioning command, never a public route."""
        if len(password) < 12 or len(password) > 128:
            raise ValueError("Use an admin password between 12 and 128 characters.")
        with self._connect() as connection:
            connection.execute("""INSERT INTO users (name,email,password_hash,created_at,role)
                VALUES (?,?,?,?,'admin') ON CONFLICT(email) DO UPDATE SET
                name=excluded.name,password_hash=excluded.password_hash,role='admin',
                token_version=users.token_version+1,blocked_at=NULL,block_reason=''""",
                (name.strip(), email.strip().lower(), _hash_password(password), datetime.now(UTC).isoformat()))
            connection.execute("DELETE FROM admin_login_attempts WHERE email=?", (email.strip().lower(),))

    def admin_login(self, email: str, password: str) -> tuple[str, UserResponse]:
        email = email.strip().lower()
        cutoff = (datetime.now(UTC) - timedelta(minutes=15)).isoformat()
        with self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            connection.execute("DELETE FROM admin_login_attempts WHERE created_at < ?", (cutoff,))
            count = connection.execute("SELECT COUNT(*) FROM admin_login_attempts WHERE email=?", (email,)).fetchone()[0]
            if count >= 5:
                raise HTTPException(429, "Too many admin login attempts. Try again in 15 minutes.")
            # Reserve the attempt before password verification, including concurrent requests.
            connection.execute("INSERT INTO admin_login_attempts(email,created_at) VALUES (?,?)", (email, datetime.now(UTC).isoformat()))
            row = connection.execute("SELECT id,name,email,password_hash,role,blocked_at FROM users WHERE email=?", (email,)).fetchone()
        valid_password = _verify_password(password, row["password_hash"] if row else self._dummy_password_hash)
        if row is None or not valid_password or row["role"] != "admin" or row["blocked_at"]:
            raise HTTPException(401, "Invalid admin email or password.")
        with self._connect() as connection:
            connection.execute("DELETE FROM admin_login_attempts WHERE email=?", (email,))
        user = UserResponse(id=row["id"], name=row["name"], email=row["email"])
        token = self._create_access_token(user, "admin")
        self.record_activity(user.id, "admin_login", "POST", "/admin/login")
        return token, user

    def admin_logout(self, user: AuthenticatedUser) -> None:
        with self._connect() as connection:
            connection.execute("UPDATE users SET token_version=token_version+1 WHERE id=?", (user.id,))
            self._record_activity(connection, user.id, "admin_logout", "POST", "/admin/logout")

    def record_activity(self, user_id: int, action: str, method: str = "", path: str = "", status_code: int = 200, note: str = "") -> None:
        with self._connect() as connection:
            self._record_activity(connection, user_id, action, method, path, status_code, note)

    @staticmethod
    def _record_activity(connection, user_id, action, method="", path="", status_code=200, note=""):
        connection.execute("""INSERT INTO user_activity(user_id,action,method,path,status_code,note,created_at)
            VALUES (?,?,?,?,?,?,?)""", (user_id, action, method, path, status_code, note, datetime.now(UTC).isoformat()))

    def _init_db(self) -> None:
        with self._connect() as connection:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS users (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL,
                    email TEXT NOT NULL UNIQUE,
                    password_hash TEXT NOT NULL,
                    created_at TEXT NOT NULL
                )
                """
            )
            self._ensure_user_column(connection, "google_sub", "TEXT")
            self._ensure_user_column(connection, "avatar_url", "TEXT")
            self._ensure_user_column(connection, "token_version", "INTEGER NOT NULL DEFAULT 0")
            self._ensure_user_column(connection, "role", "TEXT NOT NULL DEFAULT 'user'")
            self._ensure_user_column(connection, "blocked_at", "TEXT")
            self._ensure_user_column(connection, "block_reason", "TEXT NOT NULL DEFAULT ''")
            connection.executescript("""
                CREATE TABLE IF NOT EXISTS user_activity (
                    id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL,
                    action TEXT NOT NULL, method TEXT NOT NULL DEFAULT '', path TEXT NOT NULL DEFAULT '',
                    status_code INTEGER NOT NULL DEFAULT 200, note TEXT NOT NULL DEFAULT '', created_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS activity_user_time ON user_activity(user_id,created_at);
                CREATE TABLE IF NOT EXISTS admin_login_attempts (email TEXT NOT NULL, created_at TEXT NOT NULL);
                CREATE INDEX IF NOT EXISTS admin_attempt_email ON admin_login_attempts(email,created_at);
            """)
            connection.execute(
                "CREATE UNIQUE INDEX IF NOT EXISTS idx_users_google_sub ON users(google_sub) WHERE google_sub IS NOT NULL"
            )
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS password_reset_tokens (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER NOT NULL,
                    token_hash TEXT NOT NULL UNIQUE,
                    expires_at TEXT NOT NULL,
                    used_at TEXT,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY (user_id) REFERENCES users(id)
                )
                """
            )
            connection.execute(
                "CREATE INDEX IF NOT EXISTS idx_password_reset_user ON password_reset_tokens(user_id, created_at)"
            )

    @staticmethod
    def _ensure_user_column(connection: sqlite3.Connection, name: str, definition: str) -> None:
        columns = {row["name"] for row in connection.execute("PRAGMA table_info(users)").fetchall()}
        if name not in columns:
            connection.execute(f"ALTER TABLE users ADD COLUMN {name} {definition}")

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        connection = sqlite3.connect(self.db_path)
        connection.row_factory = sqlite3.Row
        try:
            yield connection
        except Exception:
            connection.rollback()
            raise
        else:
            connection.commit()
        finally:
            connection.close()


_bearer_scheme = HTTPBearer(auto_error=False)
_service_cache: AuthService | None = None


def get_auth_service(settings: Settings = Depends(get_settings)) -> AuthService:
    global _service_cache
    if _service_cache is None or _service_cache.settings.auth_db_path != settings.auth_db_path:
        _service_cache = AuthService(settings)
    return _service_cache


def get_current_user(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
    auth_service: AuthService = Depends(get_auth_service),
) -> AuthenticatedUser:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Please log in to continue.",
        )
    user = auth_service.get_user_from_token(credentials.credentials)
    request.state.current_user = user
    request.state.auth_service = auth_service
    return user


def get_current_admin(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
    auth_service: AuthService = Depends(get_auth_service),
) -> AuthenticatedUser:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise HTTPException(401, "Please log in as an administrator.")
    return auth_service.get_admin_from_token(credentials.credentials)


def _hash_password(password: str) -> str:
    salt = token_bytes(16)
    iterations = 120_000
    derived_key = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations)
    return "pbkdf2_sha256${iterations}${salt}${hash}".format(
        iterations=iterations,
        salt=base64.b64encode(salt).decode("utf-8"),
        hash=base64.b64encode(derived_key).decode("utf-8"),
    )


def _verify_password(password: str, stored_hash: str) -> bool:
    try:
        _, iterations_str, salt_b64, hash_b64 = stored_hash.split("$", 3)
        iterations = int(iterations_str)
        salt = base64.b64decode(salt_b64.encode("utf-8"))
        expected_hash = base64.b64decode(hash_b64.encode("utf-8"))
    except Exception:
        return False

    candidate_hash = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations)
    return hmac.compare_digest(candidate_hash, expected_hash)


def _hash_reset_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()
