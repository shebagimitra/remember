"""
Purpose: Demo-facing flows for the sender (interview and daily prompt card).
Input: Contracts from backend.app.contracts.
Output: Typed responses and errors from each demo step.
Called by: The API layer (C12).
Calls: backend.app.contracts.*.
If it breaks check: .kiro/specs and backend/app/demo/interview.py (C13).
"""
