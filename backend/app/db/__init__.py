"""
Purpose: Exports the public C4 API: SandboxManager, SandboxRepository, build_seed_db,
    validate_session_id, new_session_id, SCHEMA_VERSION, COMPONENT.
Input: None at runtime.
Output: Module-level re-exports of the public names.
Called by: Every other component that uses C4 (C11, C12, C14).
Calls: backend.app.db.schema, backend.app.db.session_id, backend.app.db.seed,
    backend.app.db.sandbox, backend.app.db.repository.
If it breaks check: docs/build_guide.md section C4; ensure no other public names.
"""


from .repository import SandboxRepository
from .sandbox import SandboxManager
from .schema import SCHEMA_VERSION
from .seed import build_seed_db
from .session_id import new_session_id, validate_session_id

__all__ = (
    "SandboxManager",
    "SandboxRepository",
    "build_seed_db",
    "new_session_id",
    "validate_session_id",
    "SCHEMA_VERSION",
    "COMPONENT",
)

COMPONENT: str = "C4"
