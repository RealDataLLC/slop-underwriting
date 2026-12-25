"""Sign-in for the API: every request acts as the caller, never as the app."""

import logging
from dataclasses import dataclass

from fastapi import Header, HTTPException
from supabase import Client, ClientOptions, create_client

from api.shared.supabase_client import SUPABASE_KEY, SUPABASE_URL

logger = logging.getLogger(__name__)


@dataclass
class Caller:
    """The signed-in user, and a client that Postgres and Storage see as them."""

    user_id: str
    db: Client


def require_user(authorization: str | None = Header(default=None)) -> Caller:
    """Check the caller's Supabase session and that they are a user of this app."""
    scheme, _, token = (authorization or "").partition(" ")
    if scheme.lower() != "bearer" or not token:
        raise HTTPException(401, "Sign in required")

    client = create_client(
        SUPABASE_URL,
        SUPABASE_KEY,
        ClientOptions(headers={"Authorization": f"Bearer {token}"}),
    )
    try:
        response = client.auth.get_user(token)
    except Exception as e:
        logger.info("Rejected session: %s", e)
        raise HTTPException(401, "Sign in required") from e
    if response is None or response.user is None:
        raise HTTPException(401, "Sign in required")

    # The Supabase project is shared with other apps, so a valid session alone
    # does not mean the caller is one of ours.
    user_id = response.user.id
    profile = client.table("profiles").select("id").eq("id", user_id).execute()
    if not profile.data:
        raise HTTPException(403, "This account does not have access")

    return Caller(user_id=user_id, db=client)
