# Direct asset handoff to Files Dropbox exchange (2.12.0)

Opt-in external MCP operation: `assets.exchange_dropbox`. The Controller
continues to own every generation job, managed asset, materialization limit and
immutable read. Files owns its existing upload, stat, exchange job, Dropbox
publication, receipt and acknowledgment. Hub forwards metadata once; it does not
own transfer state, credentials or original bytes. No new Controller operation,
Files tool, Studio endpoint, provider submission or remote filesystem mount is
introduced.

## Operator provisioning

The feature is disabled by default. Use a separately reviewed, private HTTPS
Files **0.5.6** endpoint, with the existing direct binary HTTP transport enabled
(`FILES_DIRECT_BINARY=1`) and the existing Dropbox exchange configured. The
version is pinned because automatic-copy exclusion and receipt schemas have been
reviewed against that version. A newer Files release needs compatibility review
before enabling this path. No TLS/proxy/firewall settings are changed here.

Enable signed Hub provenance, then privately provision these Generation MCP
environment variables outside the distribution; the export grant is independent
of the existing Files image-import grant.

- `FLAMORIS_FILES_EXPORT_ORIGIN`: fixed HTTPS Files origin, optional port; no
  userinfo, path, redirects or environment proxies.
- `FLAMORIS_FILES_EXPORT_TOKEN`: approved Files service bearer, 32–512 printable
  non-space ASCII characters. Files uses one trusted service-token group; the
  export adapter provides the additional actor and destination check, not a
  new Files per-user authorization mechanism.
- `FLAMORIS_FILES_EXPORT_GRANTS`: at most 64 entries, exactly one matching verified
  issuer/subject, one registered editable root and a pre-created dedicated folder.
  Example (synthetic values):

```json
[{"issuer":"example","subject":"client-a","root_id":"inbox","prefix":"generation"}]
```

Use a dedicated folder, not an existing project or write-once prefix. Its path
must consist of visible ASCII alphanumeric, underscore or hyphen components.
Grant neither arbitrary root/path selection nor raw Files API access to the caller.
Keep Dropbox credentials in Files. Do not put secrets in a Hub catalog, tool
arguments, logs or chat. Preserve settings across compatible updates and keep the
endpoint, grant and retained File/Generation receipts stable while a handoff has
an unconfirmed outcome. A configuration migration is an operator decision, not
a retry. Refresh the matching 30-tool Hub catalog following upstream deployment.

## Call and verify

1. Obtain a completed asset from `assets.list`. Use `assets.prepare` to pin its
   SHA-256 (64 lowercase hex digits, without prefix). Only assets carrying the
   exact verified caller's external issuer/subject are eligible; legacy unsigned
   outputs and other actors' assets fail closed.
2. Record a private random canonical UUIDv4 for this exchange. Call:

```json
{
  "asset_id": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa:000",
  "sha256": "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb",
  "job_id": "b243858a-8376-46ee-b50b-e8c24cadcb82"
}
```

3. Generation re-prepares the same asset/digest, reads and verifies at most
   256 KiB per internal Controller read, combines up to 4 MiB in memory, and
   uses Files' raw binary upload lease. Neither original bytes nor lease
   credentials cross MCP/Hub. Files' create-only upload uses a deterministic
   UUID derived from the exchange UUID; the destination includes the exchange
   and asset IDs to reject changed bindings. Files must verify the full SHA-256
   and size before the adapter starts `files_exchange_start` with that same
   exchange UUID and expected digest. Source names are restricted to portable
   generated filenames; the configured folder must already exist.
4. `exchange_started: true` means Files returned the matching durable exchange
   receipt, not that Dropbox received the file. Files 0.5.6 includes a nullable
   `error` field in this receipt; `error: null` is not an API failure. A non-null
   error, non-200 HTTP status, or mismatched receipt remains unconfirmed. Inspect
   `phase` and call
   Files' `files_job_get` on the same job ID; if it failed, use Files' existing
   explicit recovery procedure. Wait for `cloud_ready`, verify exact cloud
   revision, size and content before `files_exchange_ack` on the original UUID
   with the **prefixed** `files_sha256`. Ack only after actual receipt.
5. If `exchange_started: false`, inspect `stage` and `reason`; outcome is
   unconfirmed, never a delivery claim. Check the existing Files exchange/upload
   receipt, resolve errors or permission issues first, and explicitly repeat the
   same three arguments under unchanged operator settings. The Files upload
   offset and pending chunk digest are authoritative. No automatic retry, new
   UUID, fallback transfer, deletion or acknowledgment follows an error.

The first slice supports **1 GiB per asset** (Files direct-upload limit, independent
of its 10 GiB Dropbox exchange limit). One export runs per Generation process.
The bounded data/Files-control phase has a 45-second call budget, following
Controller's independently bounded prepare; repeat the exact same request for a
long-running upload. Files retains interrupted uploads and completion records.
Files can reject for disk, quota, authorization or conflict; no limits increase.
The verified export copy uses an `exchange-keep-` name, explicitly excluding it
from Files 0.5.6 automatic-copy cleanup. The original Generation output and the
Files copy are retained; the adapter never acknowledges or deletes anything.
Operator-controlled cleanup policy is not changed.

Unit tests use synthetic bytes and fake private HTTPS endpoints to exercise
checksums, ownership, version/transport gates and lost responses. Deployment,
real TLS, Files storage/Dropbox authorization, actual cloud receipt, original-byte
retrieval in the client and audio playback are separate acceptance gates.
