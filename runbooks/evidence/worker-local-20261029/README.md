# Worker active local evidence / 2026-10-29

This package makes the measurements reviewable from the Infra PR. No AWS resources, real credentials, production DB or actual Provider were used. This is a Windows native process test, not Linux cgroup/OOM/EKS performance evidence.

Source: labbit-app `69a3893ecba5168523be7cfd0de8976bd2aab6fe`, Go1.27.1 Windows/amd64, PostgreSQL16.15, Python3.12/psutil7.2.2. App production source was unchanged. Added integration harness uses existing app test fixtures. Backend production executable runs separately from fixture/DB/load generator. GOMAXPROCS2/2logical CPU affinity, no CPU/memory hard quota, no GOMEMLIMIT. Windows working set/private bytes differ from Linux memory metrics.

`active-backend-profile.json` is the exact offline Helm render used by the harness from local GitOps common-app changes based on PR89 `9d04649df2176e11b61421c70860b96c2da41e89` plus overlays. It contains no Secret value and is **not deployable** (invalid Origin, missing CSI). Image tag in this render is NOT the tested executable version: the native executable was built from the app commit above. Harness only checks resources/strategy and uses roles; other production env is not applied. Actual common-app change is a separate GitOps owner review, NOT delivered to GitOps main by this Infra PR.

## Reproduce without AWS (Windows)

Use a disposable loopback PostgreSQL with user `postgres`, port55457, database `postgres`, local trust authentication only. Never expose that trust configuration outside loopback. The harness creates/migrates/drops separate test DBs. No production DSN is needed.

Arrange a work folder containing sibling `lbt57-worker-local` (app checkout at pinned commit) and `lbt57-local-db` (tools/results). This layout is required by the unchanged measured `measure.py`; keep this evidence folder intact as the original.

1. Clone `https://github.com/ktcloud4-SL/labbit-app.git` into `lbt57-worker-local`, checkout pinned commit, copy `osaka_resource_local_test.go` to `internal/server/app/`.
2. From app root: `go build -o ../lbt57-local-db/labbit-server.exe ./cmd/labbit-server` then `go test -c -tags=integration -o ../lbt57-local-db/resource-test.exe ./internal/server/app`.
3. Copy `measure.py` and `active-backend-profile.json` to `lbt57-local-db`. Install `python -m pip install psutil==7.2.2` (or its local python-deps folder). Start the disposable PostgreSQL as above. Clear unrelated LABBIT_* / GOMEMLIMIT test overrides. Use ordinary development environment only.
4. In PowerShell set `$env:OSAKA_BACKEND_PROFILE` to the absolute path of the copied JSON, then from `lbt57-local-db` run `python measure.py worker-code-login32 32`. Runner sets loopback test DSN/server path/32login streams. It prints only profile/result markers, not DSN/token values.
5. Confirm test exit0; inspect result/json. Verify test DB count `SELECT count(*) FROM pg_database WHERE datname LIKE 'labbit_it_%'` is0, stop disposable PostgreSQL, confirm port55457 no longer listens. The harness cleans Backend child and Connector clients; unexpected interruption requires inspecting only this disposable test's child/DB before cleanup.

## Observed / limitations

60sec closed-loop load: GET3497, login1888,72items/24operations succeeded,maxWorker4,errors0 excluding context-cancelled requests at shutdown. Worker saturation is concentrated in first~27sec; not60sec continuous full load. Provider replies are synthetic success after1.5sec, real HTTP/auth/ConnectorHELLO/WSS/Postgres migration+claim+result paths are exercised. No actual VM/Reset/Cleanup/Terminal/Live payload/Istio/other node Pods/DR fencing or Linux quota/OOM.

Backend average936.316728m; max working set347.0390625Mi/private377.20703125Mi. 100ms CPU peaks include sampling/accounting noise and are not performance guarantees. Original raw samples/log and executable SHA256 are in manifest. Tool binaries/PG distribution are NOT committed; rebuild from pinned source. Binary hash varies with local paths/build environment; identifies observed execution only.

Actual run cleanup: fixtureDB count0, pg_ctl fast stop success, no listener55457. This evidence does not establish Single Writer, safe Worker activation, RTO/RPO or AWS deploy readiness.
