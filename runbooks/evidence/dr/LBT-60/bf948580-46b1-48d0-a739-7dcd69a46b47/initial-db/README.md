# LBT-60 initial RDS replication evidence

RUN_ID: bf948580-46b1-48d0-a739-7dcd69a46b47
Execution date: 2026-11-05 (all times below UTC)
Evidence owner: Seobin
Recipient verification: pending

The Seoul migration completed at 01:14:55Z. The seed and verify jobs completed at
01:21:46Z and 01:21:54Z. The Osaka read-only comparison at 02:01:04Z matched
migration versions, names and checksums for 000001 through 000010 and all ten
synthetic fixture rows (one organization, four users, one class, four memberships).

The Osaka read replica of the Seoul source reported available/replicating. The saved CloudWatch ReplicaLag samples from 01:59Z through
02:08Z range from 8 to 308 seconds. In a separate WAL observation at 02:11:10Z,
Osaka receive/replay both matched the previously observed Seoul flush position
0/4C000510. The WAL result covers that observed boundary only.

| File | Provenance |
| --- | --- |
| [Seoul seed](data/seoul-seed.jsonl) and [verify](data/seoul-verify.jsonl) | Byte-identical copies of the archived filtered Kubernetes Job logs |
| [Osaka readback](data/osaka-static-fixture-readback.jsonl) | Byte-identical copy of the archived synthetic fixture query result |
| [Migration and comparison](data/migration-and-fixture-comparison.json) | Selected fields from the archived Job status and read-only SQL verification records |
| [Replication observations](data/replication-observations.json) | Selected fields from the archived CloudWatch/RDS and WAL observations |

The summary JSON files identify their local source records by filename and SHA-256.
Internal endpoints, AWS identifiers, credentials and management-session details are
excluded from this package. The restricted source records remain in the owner's
local archive.

[SHA256SUMS](SHA256SUMS) covers the five shared data files and this summary. From the
downloaded commit's package directory, run `sha256sum -c SHA256SUMS` or compare each
listed digest using PowerShell `Get-FileHash -Algorithm SHA256`.

Scope: initial replication and static synthetic data consistency. Formal G5
acceptance, failover, failback, and RTO/RPO measurement are outside this evidence.
The LBT-60 continuous ACK Ledger and its seal are a separate evidence set.
