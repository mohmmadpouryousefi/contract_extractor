## Termination For Convenience
- GLOBALTECHNOLOGIESLTD: model=True, CUAD=No, clause empty.
  "Either Party shall have the right to terminate this Agreement with notice" → likely CUAD label error. Not relabeled.
- ATMOSENERGYCORP: model=True, CUAD=No. Month-to-month evergreen ended by notice.
  CUAD treats this as renewal termination, not TFC → clarify in prompt v2.

## Agreement Date
- Zounds: "dated effective October 3, 2018" → model only set effective_date; CUAD uses it for both → prompt v2.