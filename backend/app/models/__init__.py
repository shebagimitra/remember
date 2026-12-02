"""
Purpose: Exports the public C5 API: ModelClient, ModelAdapter, create_model_client, doctor_ping,
    DoctorReport, and the transport failure types.
Input: None at runtime.
Output: Module-level re-exports of the public names.
Called by: C7, C8, C10, C13, C18 (through ModelClient), and C12 (lifespan, aclose).
Calls: backend.app.models.adapter.
If it breaks check: docs/build_guide.md section "C5: Model Adapter"; ensure no other public names
    and that no module outside adapter.py imports a provider SDK.
"""

from .adapter import (
    DoctorReport,
    FailureKind,
    ModelAdapter,
    ModelClient,
    TransportFailure,
    create_model_client,
    doctor_ping,
)

__all__ = [
    "DoctorReport",
    "FailureKind",
    "ModelAdapter",
    "ModelClient",
    "TransportFailure",
    "create_model_client",
    "doctor_ping",
]
