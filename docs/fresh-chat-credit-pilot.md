# P0.1 – Shared credits (pilot)
Deploy only with compatible AI Engine PR #9. Existing credit ledger is not
replicated; the Engine remains authoritative. Enable FRESH_CHAT_BILLING_UI
to show balance/activity in the profile. The Engine controls enforcement
through FRESH_CHAT_CUSTOMER_BILLING; UI alone does not activate billing.
Current pilot requires an already-linked central Fresh Account. Local-only
test accounts are not automatically linked or charged. Complete explicit
account linking before general rollout. Advisor is unchanged. Check paid
text/search, zero balance, identity isolation, retry handling, and receipt.
No production acceptance yet.
