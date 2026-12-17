# ADR-0008 — Scene compare, highlight and share links: frozen, redacted, licence-aware

Status: accepted (2026-12-17) · Roadmap R2 T15 · PRD PR-10 · TDD §06/§07 · Master §11 `scene.share`

## Decision
* **Highlight** (`scene.highlight`) marks up to 5 assets and/or a metric with a plain-text note (≤140 chars,
  whitespace-collapsed, never interpreted as markup). It is presentation only: the scenario revision and the run are
  unchanged, so a highlight can never invalidate or silently alter results.
* **Compare** (`scene.compare`) works on two scenes the caller can see that both have a current run. It reports
  cost, savings, peak import, import energy and battery throughput (b − a), the changed profile parameters, and
  per-interval cost deltas only when both runs cover the same day (otherwise price conditions differ and the deltas
  would mislead).
* **Share** (`scene.share`) publishes a *snapshot* taken at creation. Later edits to the scene never reach the link.
  * Guarded write: `write` scope, preview → HMAC confirmation token bound to tenant, scene, expiry and
    `include_details` → commit with an Idempotency-Key. A token minted for a redacted share cannot publish details
    or a longer expiry.
  * Redacted by default. The snapshot keeps equipment sizes, savings as a percentage of the no-battery baseline,
    binding-constraint names, highlights and (if licensed) prices. It drops load, import/export, PV, the battery
    schedule and state of charge, euro costs, location and consumption parameters. Each of these reveals the
    household's consumption: the no-battery import series *is* the load curve, the evening discharge mirrors it,
    and euro costs scale with it. A synthetic demo house is shared in full; a user-supplied one only with
    `include_details=true`, which the confirmation binds (explicit consent) and the page states.
  * Licence-aware prices. Runs now record `price_source_ids`. A snapshot includes the price series only if every
    source's redistribution status is `allowed` or `attribution`; Energy-Charts (`internal_only`) and unverified
    sources are withheld with a notice. Runs that predate source recording are treated as unknown and withheld.
  * Expiry 1–168 h (default 24); owner-only revocation; both audited.
  * The link token is `share_id.HMAC(secret, share_id)`. Nothing stores it: not the shares table, not the
    idempotency record (the stored response omits it and replays re-derive it), not the audit log. A database copy
    without the secret cannot reconstruct links.
  * Resolving needs no account and is rate-limited. Unknown, tampered, expired and revoked links return the same
    `NOT_FOUND` message, so the endpoint is not an existence oracle; another tenant cannot preview, share or
    revoke a scene it does not own (also `NOT_FOUND`).
* The web app shows a share as a read-only postcard at `/#shared/<token>`. Creating shares is an agent/API action
  (MCP `scene_share_preview` → `scene_share`); the browser runs as an anonymous principal without `write`.

## Consequences
* Shares of real-price runs show no price curve until a redistributable price source (ENTSO-E terms or a licence)
  is configured. That is intended.
* The HMAC secret (`NORDGRID_SECRET` or `data/secret.key`) now also protects share links; rotating it invalidates
  every outstanding link.

## Tests
`tests/test_shares.py`: redacted snapshot equals the preview and leaks no consumption keys or values; snapshot is
frozen; synthetic vs consented detail; confirmation bound to parameters; idempotent replay; token absent from
shares/idempotency/audit tables; tampered/unknown/expired/revoked look identical; cross-tenant isolation;
internal-only prices withheld; highlight leaves revision/run unchanged; compare REST/MCP parity. E2E: dead link page.
