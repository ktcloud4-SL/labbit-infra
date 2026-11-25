# Windows CI budget follow-up

Related LBT-60 / Draft PR57. PRE_MERGE_AUDIT.md applies; the full prior audit at
commit dbc683dce74e858cab513c23525e78658ad1c4a7 remains the runtime review basis.
Latest LBT59#11242, LBT60#11241/43 and Confluence63275012v14 are unchanged.
No Worker/Backend/HTTP/DB/Connector/GitOps/approval contract is introduced here.

Finding F-S3-CI-TIME-01 / P3 was reported to the user before correction:
workflow Windows job timeout10 left no startup/cleanup margin around the actual
64-test duration586.337s. In Actions44439434626, Windows job135276304660 recorded
`Ran 64 tests in 586.337s` and `OK`, but overall job conclusion was CANCELLED.
The test step itself was SUCCESS; the log contains no explicit timeout error.
Budget exhaustion is an inference from timing, not a confirmed cancellation cause.
Do not call that job SUCCESS. Linux job135276304295 was SUCCESS: runtime386,
common predicates138, examples4, rehearsals7+9 and Terraform Mock6+8.

Correction: Windows timeout15; no test removal, skip, retry or runtime source
change. Attributes only preserve this new CI packet's exact log bytes. Tests
and all13 runtime/fixture source hashes remain identical to dbc683d. No repeat
of unrelated local suites is necessary for the timeout-only change; workflow
YAML/command typing, Windows64 discovery and the139-check prior evidence are
rechecked. A new exact-head CI run is separate from these original results.

`linux-original.decoded.log` and `windows-original.decoded.log` are the connector's
decoded GitHub job log text re-encoded as UTF8 with LF line endings, not the original downloaded ZIP.
The original run/job links above and exact checkout merge449cba2 into main2f34902
identify tested sources. They include the initial cancellation rather than
overwriting it with a later success. The prior11/13,11/18,11/19 packets retain
their historical bytes; their inventories describe their respective commits.

The cumulative file inventory and exact timeout/source checks are in validation.
Independent reviewer checks the timeout diff, raw decoded outcomes and unchanged
runtime bytes. Actual AWS/Slack/cloud resource lifecycle is NOT RUN; all prior
FAIL/four NOT_VERIFIED/HOLD remain. No merge, spending, execution GO or message
permission follows from this CI adjustment. An initial inline PowerShell/Python
validation command failed at shell quoting/SyntaxError before tests ran; the
file-based checker performed the subsequent actual YAML/source checks.

Final independent closure: /root/review_activation_impact verified semantic
timeout-only diff, cumulative61 paths/inventory60 SHA, tested13 unchanged, old
packets55 unchanged outside shared attributes/workflow, raw decoded log identity
(Windows LF normalization), credential scan0 and staged/unstaged checks PASS.
No additional blocking finding in this CI-only scope. Local YAML/source checks
passed140. Suitable for the existing Draft PR; new exact-head CI remains pending
until its own run completes. No runtime or real recovery completion is claimed.
