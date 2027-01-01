# Native YuE2 integration candidate

The pinned Controller candidate adds opt-in schema-15 `music-compose` and
`music-native-generate` recipes through the existing `workflows.*` / `jobs.*` /
`assets.*` operations. The external 25-tool schemas are unchanged; Studio calls
the authenticated Controller HTTP on the same authority, never MCP internally.
LTX, SeedVR2, RIFE and SeedVC retain their contracts. Standalone schema-5
execution has been retired. See [archive and job handling](LEGACY_RETIREMENT.md).

This facade inherits `FLAMORIS_YUE2_COMFY_CONFIG` from Controller settings. It is
unset by default. Exact operator node/checkpoint/manifest approval, bounded native
ABC/WAV/metadata roles, reservation/unknown/no-replay and scoped cancellation are
owned by Controller. No downloads, GPU activation or direct audio graph endpoint
is introduced. Model quality and installed compatibility are separate from CI.

Controller 2.10.1 supports two exact upstream source revisions and advertises
the selected profile revision without altering the MCP schemas. Consult the
Controller native music guide for source revision qualification, immutable
profile migration and bounded preflight diagnostics. Do not refresh approvals
automatically; an installed GPU acceptance remains separate.

Source testing includes native descriptor/build/three independent seed mapping
and common MCP admission, alongside existing transport/provenance/job/asset and
video/audio tests. Controller owns real adapter simulation and the five-family
shared-admission matrix; Studio owns account/CSRF/editor/download tests. No merge,
release publication, Hub catalog mutation or production deployment is performed.
