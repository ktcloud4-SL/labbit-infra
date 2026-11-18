# LBT-60 Stage 2B actual deployment, collection and Writer readback

2026-11-13 KST. **Scoped execution verified; independent QA and Stage 2 completion remain pending.**

## Source, authorization and scope

Tracked source: PR #56, `codex/docs/LBT-60-dr-stage2-preparation`, HEAD `e9b764248f5a68d1c3e2f23f0ce896f3657a90fb`, tracked tree clean. No tracked code change/commit/push. Existing cumulative 165-file PR audit is historical; this operation audits actual inputs/plan/new ignored callers/Evidence against unchanged source. Current helper source is preserved in `archive-operation-02/tested-helper.py`.

User authorized remaining Stage 2 AWS work with advance notice for impact; later identified Heecheol as admin5. Actual IAM lookup confirmed `arn:aws:iam::299311846289:user/admin5`, UserId `AIDAULMDAKOI6YFAUJWMS`. Operator is admin3. `authorization-scope.json` and deployment references identify those instructions and previously selected 5USD/30-day trial policy. They are not authenticated PM budget settlement, final cost/resource acceptance or QA sign-off. Latest consulted SSOT: Jira LBT-60 comments11222/11224/11225 and Confluence62881813 PM role/necessary-Evidence30-day direction, recorded in the earlier readback packet.

The user was notified before creating the isolated 16 resources; actual saved plan and an independent reviewer verified 16create/0existing-update/0destroy. New state key `osaka/dr-evidence-storage/terraform.tfstate` is separate from existing 2A/core infrastructure. No existing admin5 identity policy, Slack Sender permission, app, DB, DNS or GitOps mutation.

## Actual results

- Dedicated bucket: `labbit-osaka-dr-evidence-299311846289-trial01`, Osaka, ExpectedBucketOwner299311846289.
- Six S3/protection resources, five IAM roles and five inline policies applied. State16 equals plan addresses; fresh post-apply plan exit0/NO_CHANGES.
- Actual readback matches VersioningEnabled, AES256, four public blocks, BucketOwnerEnforced, Osaka location and planned TLS/conditional-create policies.
- Exact admin3 trust for Collector/Writers, exact admin5 trust for QA roles. No root/wildcard/Slack Sender trust or user policy expansion.
- Source logs: `/aws/lambda/labbit-dr-slack-trial-sender`, fixed half-open `2026-11-12T02:00:00Z` through `02:30:00Z`. Scope bytes SHA `ef6becc0bea8b95c5e3b355500a3072353c8e65e23bd200fb8df2459d0575751` unchanged; its old retention7 metadata is historical, current actual retention30 is separate readback.
- Collector live session: 3 streams,10 Logs pages,15 events,4 expected Invocation IDs. Independent local aggregate check: START4/END4/REPORT4. Pagination `TERMINATED_FOR_OBSERVATION`; late-arriving/expired/externally removed events and AWS HTTP wire authenticity are not proven.
- Collector pages committed into CurrentUser DPAPI/user-only DACL SQLite outside Git: `C:/Users/user/AppData/Local/LabbitDrEvidence/cw-20261113-01-collector`. Writer metadata journal is sibling `cw-20261113-01-writer`. Keep both; do not put decrypted logs/package in Git or chat.
- Writer assumed its separate role, conditional single PutObject then **the returned VersionId** GetObject. Package26,449bytes, SHA256 `4c86b4c04fd5ff6fe718e181727dc5a26588eb86480aceefd01ee43888107f76`, AES256 confirmed.
- Key `cloudwatch-archive/slack-2a-20261112-f37f853a/cw-20261113-01/archive.json`; VersionId `DioUjQ7yeoa0oKMI2PrOnHIYgX1kkUBk`.
- Manifest bytes SHA256 `ac97e778d1b18766c0059f6334f6aa14919bd179a1cde0ad695db5065b5c6233`. Preserve the exact `archive-operation-02/manifest.json` bytes when handing off.
- Actual read-only negative probes: Collector S3 listing denied; Archive Writer other-prefix GET denied; admin3 assuming admin5 QA role denied. All three returned AccessDenied. No negative PUT/delete or live failure injection was attempted; these are not proof of every IAM/SCP boundary.
- Final Slack configuration remains delivery=false and same modification instant; CW retention30 confirmed. No new Slack invocation/send or service recovery action.

## Traceability and test boundaries

| Requirement / SSOT | Implementation | Verification / remaining limit |
| --- | --- | --- |
| Isolated storage, prefix/trust separation / 2B Terraform, Jira11222 | Root `aws/terraform/environments/osaka/dr-evidence-storage` unchanged e9 | Actual reviewed plan/apply/state16, S3 readback; independent admin5 session pending |
| Fixed scope, durable pages, unknown-no-retry / Collector runbook | `dr_cloudwatch_collector.py`, `dr_archive_journal.py` | Windows41 offline tests passed skip0; actual10 pages/DPAPI commits; independent no-network read-only journal replay |
| Conditional write, pinned version/SHA / Writer runbook | `dr_archive_storage.py` | Windows34 offline tests passed skip0; actual Writer PUT+GET/SHA/AES256. Negative-write policy effects not live-tested |
| Separate independent Reader / Jira11222 | QA-only role trust and version-read policy; disabled handoff request | admin3 cannot assume QA role; admin5 actual Reader is NOT_VERIFIED |
| 30-day necessary Evidence / Confluence62881813, Archive execution plan | No lifecycle/delete permissions; manual preserve policy | `max(integrity07:45:19.476576,version07:45:20)+30days = 2026-12-13T07:45:20Z`; not WORM/admin-proof preservation |
| Four safety gates/HOLD / common contract | Existing receipts, manifest, summary | All NOT_VERIFIED and recovery_authorized=false retained; no DR authorization |

Collector41 + Writer34 are offline fake/Stubber/local Windows tests; no skip. Related identity16/Adapter20/replica16 tests and two actual read-only cohorts are recorded in the separate earlier readback audit, not counted as new Archive tests. Initial missing-SDK test launch and wrong GitOps pin are preserved there. This operation did not rerun the entire historical CI suite or deploy 2C Lambda/SFN.

HTTP/Connector/Realtime/DB schema/product runtime contracts are unaffected: no service request, DB/migration/Provider action or product code change. Local DPAPI and SQLite checks do not prove disk backup recovery, physical power-loss durability, hostile admin resistance or global locking.

## Findings, failures and independent audit

F-ARCHIVE-LIVE-01 / P2 local caller: initial helper line63 signed global IAM endpoint requests in Osaka, causing actual GetRole SignatureDoesNotMatch before Collector, AssumeRole or upload. Reported to user before correction. `archive-operation/` preserves original source/actor/diagnostic/finding; it has no page journal or write. Only IAM signing region was corrected to us-east-1 and output split into `archive-operation-02`; all STS/Logs/S3 targets remain Osaka. Fresh invocation succeeded. This was not an UNKNOWN mutation retry.

Helper uses assertions and was explicitly run without PYTHONOPTIMIZE/-O. STS sessions last900seconds, shorter than the30minute operation window; expiration must HOLD, not auto-renew or blindly retry. No mutation retry, overwrite, cleanup or QA impersonation was used.

F-ARCHIVE-LIVE-02 / P3: `readonly-permission-probes.json:5-32` retained AccessDenied and UTC but omitted exact API/target/role. User notified before supplement. `readonly-permission-probes.provenance.json` now binds its original SHA to the existing executed command's safe operation/parameters/requested role/session. It is explicitly post-hoc command provenance, not a fresh AWS query or provider audit record; original RequestIds and separate assumed-role STS attestations remain unavailable. Treat these three negative results as operator-observed command-linked checks, not independent QA identity/readback evidence. No new negative trial was performed.

Independent reviewer `/root/review_stage2_live_retention` checked the actual saved plan and both caller versions. Post-run, it opened SQLite read-only, verified CurrentUser DACL/DPAPI record cipher chain/head, then replayed in memory with network/append forbidden and recorded FINAL times. Collector24 and Writer8 records, reconstructed package/manifest SHA, source binding, version, AES256, counts and preserve-until matched; journal file hashes unchanged. Actual AWS calls by reviewer0. See `independent-review.json`. This is technical audit, **not Heecheol's independent AWS Reader acceptance**.

## QA handoff and lifecycle

`qa-reader.DISABLED.request.json` contains actual destination/hash/role metadata but stays DISABLED/read=false, work window and approval/path references unfilled. It is preparation, not an execution request. QA must use admin5's own authenticated source, a separate session/path and current approved work window; trust is restricted to admin5. Do not use admin3 or replace trust to impersonate the QA identity.

QA role: `arn:aws:iam::299311846289:role/labbit-dr-archive-cw-20261113-01-qa_reader`. Hand off exact manifest bytes and SHA through an approved path, verify STS/RoleId, then GetObjectVersion for the pinned version and compare bytes/SHA. Actual independent access, preservation ownership/cost and QA acceptance remain pending. No message was sent on the user's behalf.

Minimum preservation: **2026-12-13 07:45:20 UTC / 16:45:20 KST**; QA-pending review every7days. Keep new Evidence bucket/protections/roles, state and the original 2A Evidence during environment shutdown. `enable_archive=false`, changing collection/trial IDs, role trust replacement or destroy is not a stop switch; it can remove QA access. No automatic lifecycle expiry or deletion was configured. Monthly5USD is a management threshold, not billing enforcement or proof of actual cost0.

Current conclusion: deployment + actual Collector + Writer version readback are **PASS_SCOPED**. Independent Reader, full2B/2A-06 cost/resource acceptance, 2C integration and whole DR are not complete. `execution_gate=HOLD`, `recovery_authorized=false`; REQUIRED_SETTINGS/RUNTIME_PROVENANCE/SERVICE_FUNCTIONS/SINGLE_WRITER remain NOT_VERIFIED. No PR push/merge/publication performed.
