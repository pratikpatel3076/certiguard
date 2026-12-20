"""Logins, roles, rate limits and the audit trail (R4).

  * Passwords are stored only as bcrypt hashes.
  * A login returns a signed token (JWT, HS256) holding the user's id and
    role; the signing secret comes from .env.
  * Every protected route names the roles it allows: no token gives 401, a
    token with the wrong role gives 403 (and the refusal is written to the
    audit log).
  * The main routes are rate-limited per client: past the limit they answer
    429 with a Retry-After header.
"""
import threading
import time
from collections import defaultdict, deque
from datetime import datetime, timedelta, timezone

import bcrypt
import jwt
from fastapi import Depends, HTTPException, Request
from sqlmodel import Session, select

from app import config
from app.db.database import get_session
from app.db.models import AuditEntry, Role, User

ALGORITHM = "HS256"


# ------------------------------------------------------------- passwords --
def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("ascii")


def check_password(password: str, hashed: str) -> bool:
    try:
        return bcrypt.checkpw(password.encode("utf-8"), hashed.encode("ascii"))
    except ValueError:
        return False


# ---------------------------------------------------------------- tokens --
def make_token(user: User) -> str:
    now = datetime.now(timezone.utc)
    claims = {"sub": str(user.id), "role": user.role.value, "iat": now,
              "exp": now + timedelta(hours=config.JWT_HOURS)}
    return jwt.encode(claims, config.JWT_SECRET, algorithm=ALGORITHM)


def _user_from_request(request: Request, session: Session):
    header = request.headers.get("authorization", "")
    if not header.lower().startswith("bearer "):
        return None
    try:
        claims = jwt.decode(header[7:].strip(), config.JWT_SECRET, algorithms=[ALGORITHM])
        user = session.get(User, int(claims["sub"]))
    except (jwt.PyJWTError, KeyError, ValueError):
        raise HTTPException(401, "Your login has expired. Log in again.")
    if user is None or not user.is_active:
        raise HTTPException(401, "Your login has expired. Log in again.")
    return user


def optional_user(request: Request, session: Session = Depends(get_session)):
    """The logged-in user, or None for an anonymous request."""
    return _user_from_request(request, session)


def require(*roles: Role):
    """Dependency: the request must come from a logged-in user with one of `roles`."""
    allowed = {r.value for r in roles}

    def check(request: Request, session: Session = Depends(get_session)) -> User:
        user = _user_from_request(request, session)
        if user is None:
            raise HTTPException(401, "Log in to do this.")
        if user.role.value not in allowed:
            record(session, user, "access_denied", target=f"{request.method} {request.url.path}",
                   detail=f"needs {' or '.join(sorted(allowed))}", request=request)
            raise HTTPException(403, f"A {user.role.value} account can't do this. "
                                     f"It needs a {' or '.join(sorted(allowed))} account.")
        return user
    return check


def actor_label(user):
    return f"{user.email} ({user.role.value})" if user else "anonymous"


# ------------------------------------------------------------ audit trail --
def client_ip(request: Request):
    return request.client.host if request and request.client else None


def record(session: Session, user, action, target=None, detail=None, request=None, actor=None):
    """Write one audit entry. Never pass passwords, tokens or document text."""
    session.add(AuditEntry(user_id=user.id if user else None,
                           actor=actor or (user.email if user else "anonymous"),
                           role=user.role.value if user else None, action=action,
                           target=target, detail=detail, ip=client_ip(request)))
    session.commit()


# ------------------------------------------------------------ rate limits --
class RateLimiter:
    """Sliding one-minute window per (bucket, client)."""

    def __init__(self):
        self._hits = defaultdict(deque)
        self._lock = threading.Lock()

    def hit(self, key, limit, window=60.0):
        """Count one request; return seconds to wait if over the limit, else 0."""
        now = time.monotonic()
        with self._lock:
            q = self._hits[key]
            while q and now - q[0] >= window:
                q.popleft()
            if len(q) >= limit:
                return max(1, int(window - (now - q[0])) + 1)
            q.append(now)
            return 0

    def reset(self):
        with self._lock:
            self._hits.clear()


limiter = RateLimiter()


def rate_limit(bucket: str):
    """Dependency: at most config.RATE_LIMITS[bucket] requests a minute per client."""
    def check(request: Request, session: Session = Depends(get_session)):
        limit = config.RATE_LIMITS[bucket]
        wait = limiter.hit((bucket, client_ip(request)), limit)
        if wait:
            # Logged once per window, not on every refused request.
            if limiter.hit((bucket + ":logged", client_ip(request)), 1) == 0:
                record(session, None, "rate_limited", target=f"{request.method} {request.url.path}",
                       detail=f"over {limit} requests a minute", request=request)
            raise HTTPException(429, f"Too many requests. Try again in {wait} seconds.",
                                headers={"Retry-After": str(wait)})
    return check


def get_user_by_email(session: Session, email: str):
    return session.exec(select(User).where(User.email == email.strip().lower())).first()
