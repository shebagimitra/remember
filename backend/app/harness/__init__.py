"""
Purpose: Harness components for the eligibility and filtering steps.
Input: Contracts from backend.app.contracts.
Output: Typed results and errors from each harness step.
Called by: The pipeline orchestrator (C11) in backend/app/api/pipeline.py.
Calls: backend.app.contracts.*.
If it breaks check: docs/build_guide.md sections 1.9 and 2.4. Each harness module
    follows the C2 golden pattern: file header, eligible() docstring with IN/OUT/FAILS-WITH,
    AppError usage with component and step, and strict type annotations.
"""
