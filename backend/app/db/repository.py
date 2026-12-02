"""
Purpose: Typed CRUD on a single sandbox connection. Returns C1 contracts, never raw rows.
Input: A sqlite3.Connection bound to one sandbox file.
Output: C1 contract instances (Person, Relationship, Contribution, NudgeRecord, ClockState).
Called by: backend.app.db.sandbox (SandboxManager.open). Calls: backend.app.contracts.*,
    backend.app.db.schema, backend.app.clock, sqlite3.
If it breaks check: docs/build_guide.md section C4; ensure parameterized SQL and no row values in errors.
"""

from __future__ import annotations

import sqlite3
import uuid
from collections.abc import Callable
from datetime import datetime
from functools import partial
from types import TracebackType
from typing import Final, TypeVar

from backend.app.clock import require_aware_now
from backend.app.contracts.contributions import Contribution, ContributionCreate, IndexCard
from backend.app.contracts.errors import AppError
from backend.app.contracts.interactions import ClockState, NudgeRecord
from backend.app.contracts.people import Person, Relationship
from backend.app.contracts.vocab import ContributionType, ErrorCode

from .schema import decode_instant, encode_instant, storage_error

COMPONENT: Final[str] = "C4"
_T = TypeVar("_T")


def _app_error(step: str, message: str) -> AppError:
    return AppError(
        component=COMPONENT,
        step=step,
        code=ErrorCode.VALIDATION_ERROR,
        message_dev=f"{step}: {message}",
        retryable=False,
    )


def _validated(step: str, build: Callable[[], _T]) -> _T:
    try:
        return build()
    except (AppError, ValueError, TypeError, KeyError) as exc:
        raise _app_error(step, "stored row failed validation") from exc


def _require_str(step: str, name: str, value: object) -> str:
    if type(value) is not str:
        raise _app_error(step, f"{name} must be a string")
    return value


def _contribution_from_row(step: str, row: sqlite3.Row) -> Contribution:
    return _validated(
        step,
        lambda: Contribution.model_validate(
            {
                "id": row["id"],
                "sender_id": row["sender_id"],
                "recipient_id": row["recipient_id"],
                "type": ContributionType(row["type"]),
                "text": row["text"],
                "media_path": row["media_path"],
                "caption": row["caption"],
                "event_id": row["event_id"],
                "unlock_at": decode_instant(row["unlock_at"]) if row["unlock_at"] is not None else None,
                "index_card": (
                    IndexCard.model_validate_json(row["index_card"]) if row["index_card"] is not None else None
                ),
                "reveal_safe": bool(row["reveal_safe"]),
            }
        ),
    )


def _nudge_from_row(step: str, row: sqlite3.Row) -> NudgeRecord:
    return _validated(
        step,
        lambda: NudgeRecord.model_validate(
            {
                "id": row["id"],
                "sender_id": row["sender_id"],
                "recipient_id": row["recipient_id"],
                "prompt_text": row["prompt_text"],
            }
        ),
    )


class SandboxRepository:
    """Typed CRUD on one sandbox connection. All methods return C1 contracts."""

    def __init__(self, conn: sqlite3.Connection) -> None:
        self._conn = conn
        self._closed = False
        conn.row_factory = sqlite3.Row

    def __enter__(self) -> SandboxRepository:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: TracebackType | None,
    ) -> None:
        if self._closed:
            return
        self._closed = True
        try:
            if exc_type is None:
                self._conn.commit()
            else:
                self._conn.rollback()
        except sqlite3.Error as exc:
            raise storage_error("close_repository", exc) from exc
        finally:
            self._conn.close()

    # Internals

    def _require_open(self, step: str) -> None:
        if self._closed:
            raise _app_error(step, "repository is no longer open")

    def _rows(self, step: str, sql: str, params: tuple[object, ...] = ()) -> list[sqlite3.Row]:
        try:
            return self._conn.execute(sql, params).fetchall()
        except (sqlite3.Error, UnicodeEncodeError) as exc:
            raise storage_error(step, exc) from exc

    def _write(self, step: str, sql: str, params: tuple[object, ...]) -> None:
        try:
            self._conn.execute(sql, params)
        except (sqlite3.Error, UnicodeEncodeError) as exc:
            raise storage_error(step, exc) from exc

    def _require_person(self, step: str, person_id: str) -> None:
        if not self._rows(step, "SELECT id FROM people WHERE id = ?", (person_id,)):
            raise _app_error(step, "person not found")

    def _load_contribution(self, step: str, contribution_id: str) -> Contribution:
        rows = self._rows(step, "SELECT * FROM contributions WHERE id = ?", (contribution_id,))
        if not rows:
            raise _app_error(step, "contribution not found")
        return _contribution_from_row(step, rows[0])

    # Reads

    def list_people(self) -> list[Person]:
        """Return every person in insertion order.

        IN: nothing.
        OUT: list[Person].
        FAILS-WITH: AppError(C4, list_people) if the repository is closed, storage fails, or a row is invalid.
        """
        step = "list_people"
        self._require_open(step)
        rows = self._rows(step, "SELECT * FROM people ORDER BY rowid")
        return [_validated(step, partial(Person.model_validate, dict(r))) for r in rows]

    def get_person(self, person_id: str) -> Person:
        """Return one person.

        IN: person_id (str).
        OUT: Person.
        FAILS-WITH: AppError(C4, get_person) if closed, the id is not a str or is unknown, or storage fails.
        """
        step = "get_person"
        self._require_open(step)
        pid = _require_str(step, "person_id", person_id)
        rows = self._rows(step, "SELECT * FROM people WHERE id = ?", (pid,))
        if not rows:
            raise _app_error(step, "person not found")
        return _validated(step, lambda: Person.model_validate(dict(rows[0])))

    def list_relationships(self) -> list[Relationship]:
        """Return every relationship in insertion order.

        IN: nothing.
        OUT: list[Relationship].
        FAILS-WITH: AppError(C4, list_relationships) if closed, storage fails, or a row is invalid.
        """
        step = "list_relationships"
        self._require_open(step)
        rows = self._rows(step, "SELECT * FROM relationships ORDER BY rowid")
        return [_validated(step, partial(Relationship.model_validate, dict(r))) for r in rows]

    def get_contribution(self, contribution_id: str) -> Contribution:
        """Return one contribution, text verbatim.

        IN: contribution_id (str).
        OUT: Contribution.
        FAILS-WITH: AppError(C4, get_contribution) if closed, the id is not a str or is unknown,
            storage fails, or the row is invalid. No row value appears in the message.
        """
        step = "get_contribution"
        self._require_open(step)
        return self._load_contribution(step, _require_str(step, "contribution_id", contribution_id))

    def list_contributions_for_recipient(self, recipient_id: str) -> list[Contribution]:
        """Return every contribution addressed to the recipient, unfiltered, in insertion order.

        IN: recipient_id (str).
        OUT: list[Contribution].
        FAILS-WITH: AppError(C4, list_contributions_for_recipient) if closed, the id is not a str,
            storage fails, or a row is invalid.
        """
        step = "list_contributions_for_recipient"
        self._require_open(step)
        rid = _require_str(step, "recipient_id", recipient_id)
        rows = self._rows(step, "SELECT * FROM contributions WHERE recipient_id = ? ORDER BY seq", (rid,))
        return [_contribution_from_row(step, r) for r in rows]

    def list_contributions_by_sender(self, sender_id: str) -> list[Contribution]:
        """Return every contribution written by the sender in insertion order.

        IN: sender_id (str).
        OUT: list[Contribution].
        FAILS-WITH: AppError(C4, list_contributions_by_sender) if closed, the id is not a str,
            storage fails, or a row is invalid.
        """
        step = "list_contributions_by_sender"
        self._require_open(step)
        sid = _require_str(step, "sender_id", sender_id)
        rows = self._rows(step, "SELECT * FROM contributions WHERE sender_id = ? ORDER BY seq", (sid,))
        return [_contribution_from_row(step, r) for r in rows]

    def list_nudges_for_sender(self, sender_id: str) -> list[NudgeRecord]:
        """Return the sender's nudges in insertion order.

        IN: sender_id (str).
        OUT: list[NudgeRecord].
        FAILS-WITH: AppError(C4, list_nudges_for_sender) if closed, the id is not a str,
            storage fails, or a row is invalid.
        """
        step = "list_nudges_for_sender"
        self._require_open(step)
        sid = _require_str(step, "sender_id", sender_id)
        rows = self._rows(step, "SELECT * FROM nudges WHERE sender_id = ? ORDER BY seq", (sid,))
        return [_nudge_from_row(step, r) for r in rows]

    def get_clock(self) -> ClockState:
        """Return the sandbox's demo clock.

        IN: nothing.
        OUT: ClockState.
        FAILS-WITH: AppError(C4, get_clock) if closed, storage fails, or the clock row is missing or invalid.
        """
        step = "get_clock"
        self._require_open(step)
        rows = self._rows(step, "SELECT demo_now FROM clock WHERE id = 1")
        if not rows:
            raise _app_error(step, "clock row not found")
        return _validated(step, lambda: ClockState.model_validate({"now": decode_instant(rows[0]["demo_now"])}))

    # Writes

    def add_contribution(self, create: ContributionCreate, *, now: datetime) -> Contribution:
        """Store a new contribution, fail closed (reveal_safe False, no index card).

        IN: create (ContributionCreate), now (aware datetime, stored as written_at and never returned).
        OUT: the stored Contribution with a fresh id and verbatim text.
        FAILS-WITH: AppError(C4, add_contribution) if closed, create has the wrong type, sender or
            recipient is unknown, or the values cannot be stored; AppError(C4, validate_now) if now is naive.
        """
        step = "add_contribution"
        self._require_open(step)
        if not isinstance(create, ContributionCreate):
            raise _app_error(step, "create must be a ContributionCreate")
        require_aware_now(now, component=COMPONENT, step="validate_now")
        self._require_person(step, create.sender_id)
        self._require_person(step, create.recipient_id)
        contribution_id = uuid.uuid4().hex
        self._write(
            step,
            """INSERT INTO contributions
            (id, sender_id, recipient_id, type, text, media_path, caption, event_id,
             written_at, unlock_at, index_card, reveal_safe)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, NULL, 0)""",
            (
                contribution_id,
                create.sender_id,
                create.recipient_id,
                str(create.type),
                create.text,
                create.media_path,
                create.caption,
                create.event_id,
                encode_instant(now),
                encode_instant(create.unlock_at) if create.unlock_at is not None else None,
            ),
        )
        return self._load_contribution(step, contribution_id)

    def set_index_card(self, contribution_id: str, card: IndexCard) -> Contribution:
        """Store the index card and set reveal_safe from the card.

        IN: contribution_id (str), card (IndexCard whose contribution_id matches).
        OUT: the updated Contribution.
        FAILS-WITH: AppError(C4, set_index_card) if closed, an argument has the wrong type, the card
            names another contribution, the contribution is unknown, or storage fails.
        """
        step = "set_index_card"
        self._require_open(step)
        cid = _require_str(step, "contribution_id", contribution_id)
        if not isinstance(card, IndexCard):
            raise _app_error(step, "card must be an IndexCard")
        if card.contribution_id != cid:
            raise _app_error(step, "card.contribution_id must match contribution_id")
        self._load_contribution(step, cid)
        self._write(
            step,
            "UPDATE contributions SET index_card = ?, reveal_safe = ? WHERE id = ?",
            (card.model_dump_json(), 1 if card.reveal_safe else 0, cid),
        )
        return self._load_contribution(step, cid)

    def add_nudge(self, sender_id: str, recipient_id: str, prompt_text: str) -> NudgeRecord:
        """Store a nudge prompt for a sender about a recipient.

        IN: sender_id (str), recipient_id (str), prompt_text (str).
        OUT: the stored NudgeRecord.
        FAILS-WITH: AppError(C4, add_nudge) if closed, an argument has the wrong type, a person is
            unknown, the text cannot be stored, or storage fails.
        """
        step = "add_nudge"
        self._require_open(step)
        sid = _require_str(step, "sender_id", sender_id)
        rid = _require_str(step, "recipient_id", recipient_id)
        text = _require_str(step, "prompt_text", prompt_text)
        self._require_person(step, sid)
        self._require_person(step, rid)
        nudge_id = uuid.uuid4().hex
        self._write(
            step,
            "INSERT INTO nudges (id, sender_id, recipient_id, prompt_text) VALUES (?, ?, ?, ?)",
            (nudge_id, sid, rid, text),
        )
        rows = self._rows(step, "SELECT * FROM nudges WHERE id = ?", (nudge_id,))
        return _nudge_from_row(step, rows[0])

    def set_clock(self, state: ClockState) -> ClockState:
        """Replace the sandbox's demo clock.

        IN: state (ClockState).
        OUT: the stored ClockState.
        FAILS-WITH: AppError(C4, set_clock) if closed, state has the wrong type, or storage fails.
        """
        step = "set_clock"
        self._require_open(step)
        if not isinstance(state, ClockState):
            raise _app_error(step, "state must be a ClockState")
        self._write(step, "UPDATE clock SET demo_now = ? WHERE id = 1", (encode_instant(state.now),))
        return self.get_clock()
