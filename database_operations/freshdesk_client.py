"""Thin wrapper around the Freshdesk REST API (v2).

Auth: HTTP Basic with the API key as username and 'X' as password, per
Freshdesk's documented scheme. Domain/API key are read from env vars unless
passed explicitly (useful for tests).
"""

from __future__ import annotations

import logging
import os
from typing import Optional

import requests

logger = logging.getLogger(__name__)

DEFAULT_TIMEOUT = 15
PAGE_SIZE = 100


class FreshdeskClient:
    def __init__(self, domain: Optional[str] = None, api_key: Optional[str] = None, dry_run: bool = False):
        self.domain = domain or os.environ.get("FRESHDESK_DOMAIN")
        self.api_key = api_key or os.environ.get("FRESHDESK_API_KEY")
        # dry_run also honors FRESHDESK_DRY_RUN=true so it can be toggled without a code change.
        self.dry_run = dry_run or os.environ.get("FRESHDESK_DRY_RUN", "").lower() == "true"
        if not self.domain or not self.api_key:
            logger.warning("FreshdeskClient initialized without domain/api_key -- calls will fail")

    @property
    def base_url(self) -> str:
        return f"https://{self.domain}/api/v2"

    def _auth(self):
        return (self.api_key, "X")

    def list_tickets(self, updated_since=None) -> list[dict]:
        """Fetch all tickets, paginated. Optionally only those updated since a given datetime."""
        tickets: list[dict] = []
        page = 1
        params = {"per_page": PAGE_SIZE}
        if updated_since:
            params["updated_since"] = updated_since.strftime("%Y-%m-%dT%H:%M:%SZ")

        while True:
            params["page"] = page
            try:
                resp = requests.get(
                    f"{self.base_url}/tickets",
                    auth=self._auth(),
                    params=params,
                    timeout=DEFAULT_TIMEOUT,
                )
                resp.raise_for_status()
            except requests.RequestException as exc:
                logger.error("Freshdesk list_tickets failed on page %s: %s", page, exc)
                break

            batch = resp.json()
            if not batch:
                break
            tickets.extend(batch)
            if len(batch) < PAGE_SIZE:
                break
            page += 1

        return tickets

    def get_ticket(self, ticket_id: int) -> Optional[dict]:
        """Fetch full ticket detail -- description/description_text/attachments
        are included by default, no 'include' param needed."""
        try:
            resp = requests.get(
                f"{self.base_url}/tickets/{ticket_id}",
                auth=self._auth(),
                timeout=DEFAULT_TIMEOUT,
            )
            resp.raise_for_status()
            return resp.json()
        except requests.RequestException as exc:
            logger.error("Freshdesk get_ticket failed for ticket %s: %s", ticket_id, exc)
            return None

    def list_conversations(self, ticket_id: int) -> list[dict]:
        """Fetch all replies and private notes for a ticket, paginated."""
        conversations: list[dict] = []
        page = 1
        while True:
            try:
                resp = requests.get(
                    f"{self.base_url}/tickets/{ticket_id}/conversations",
                    auth=self._auth(),
                    params={"page": page},
                    timeout=DEFAULT_TIMEOUT,
                )
                resp.raise_for_status()
            except requests.RequestException as exc:
                logger.error("Freshdesk list_conversations failed for ticket %s page %s: %s", ticket_id, page, exc)
                break

            batch = resp.json()
            if not batch:
                break
            conversations.extend(batch)
            if "next" not in (resp.headers.get("link") or ""):
                break
            page += 1

        return conversations

    def list_groups(self) -> list[dict]:
        """Fetch all support groups (id + name), used to populate the project
        mapping dropdown so admins pick a group by name instead of typing a
        raw numeric ID. Paginated like /tickets and /agents -- a single
        unpaginated call silently truncates accounts with >30 groups."""
        groups: list[dict] = []
        page = 1
        while True:
            try:
                resp = requests.get(
                    f"{self.base_url}/groups",
                    auth=self._auth(),
                    params={"page": page},
                    timeout=DEFAULT_TIMEOUT,
                )
                resp.raise_for_status()
            except requests.RequestException as exc:
                logger.error("Freshdesk list_groups failed on page %s: %s", page, exc)
                break

            batch = resp.json()
            if not batch:
                break
            groups.extend(batch)
            if "next" not in (resp.headers.get("link") or ""):
                break
            page += 1

        return groups

    def update_ticket_assignee(self, ticket_id: int, responder_id: int) -> bool:
        if self.dry_run:
            logger.info(
                "[DRY RUN] Would set responder_id=%s on Freshdesk ticket %s (no write performed)",
                responder_id, ticket_id,
            )
            return True
        try:
            resp = requests.put(
                f"{self.base_url}/tickets/{ticket_id}",
                auth=self._auth(),
                json={"responder_id": responder_id},
                timeout=DEFAULT_TIMEOUT,
            )
            resp.raise_for_status()
            return True
        except requests.RequestException as exc:
            logger.error("Freshdesk update_ticket_assignee failed for ticket %s: %s", ticket_id, exc)
            return False

    def add_note(self, ticket_id: int, body: str, private: bool = True) -> Optional[dict]:
        """POST /tickets/{id}/notes. 'private' controls whether the note is
        internal-only (default) or visible to the requester."""
        if self.dry_run:
            logger.info(
                "[DRY RUN] Would add %s note to Freshdesk ticket %s: %r (no write performed)",
                "private" if private else "public", ticket_id, body,
            )
            return {"id": None, "body": body, "private": private, "dry_run": True}
        try:
            resp = requests.post(
                f"{self.base_url}/tickets/{ticket_id}/notes",
                auth=self._auth(),
                json={"body": body, "private": private},
                timeout=DEFAULT_TIMEOUT,
            )
            resp.raise_for_status()
            return resp.json()
        except requests.RequestException as exc:
            logger.error("Freshdesk add_note failed for ticket %s: %s", ticket_id, exc)
            return None

    def add_reply(self, ticket_id: int, body: str) -> Optional[dict]:
        """POST /tickets/{id}/reply -- sends a public reply, emailed to the requester."""
        if self.dry_run:
            logger.info(
                "[DRY RUN] Would add public reply to Freshdesk ticket %s: %r (no write performed)",
                ticket_id, body,
            )
            return {"id": None, "body": body, "dry_run": True}
        try:
            resp = requests.post(
                f"{self.base_url}/tickets/{ticket_id}/reply",
                auth=self._auth(),
                json={"body": body},
                timeout=DEFAULT_TIMEOUT,
            )
            resp.raise_for_status()
            return resp.json()
        except requests.RequestException as exc:
            logger.error("Freshdesk add_reply failed for ticket %s: %s", ticket_id, exc)
            return None
