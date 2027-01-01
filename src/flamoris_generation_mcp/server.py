"""Typed MCP tools served over stdio or HTTP, with one process-owned authority."""

import argparse
import asyncio
from contextlib import asynccontextmanager
from typing import Annotated, Any, Literal

import httpx
from flamoris_generation_controller.config import Settings as ControllerSettings
from flamoris_generation_controller.contracts import API_PATH, CallerContext, ControllerError
from flamoris_generation_controller.http_api import HTTPAPI
from flamoris_generation_controller.jobs import GenerationBusyError
from flamoris_generation_controller.providers import ProviderError
from flamoris_generation_controller.runtime import GenerationController
from flamoris_generation_controller.transfers import CHUNK_BYTES
from flamoris_update_core.admission import register_boot
from mcp.server import MCPServer
from mcp.server.mcpserver import Image
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations
from pydantic import Field, StrictInt
from starlette.requests import Request
from starlette.responses import JSONResponse

from . import __version__
from .config import ModelKind, Settings
from .files_export import (
    ASSET_PATTERN,
    DIGEST_PATTERN,
    JOB_PATTERN,
    ExportRejected,
    export_asset,
)
from .files_import import Source, import_files
from .provenance import ProvenanceIngress, current_provenance


def _training_error(exc: ControllerError) -> ToolError:
    if exc.code in {
        "lora_forbidden",
        "lora_not_available",
        "lora_parent_mismatch",
        "lora_permission_denied",
        "lora_verification_failed",
    }:
        return ToolError(exc.code)
    return ToolError("Generation operation unavailable")


def create_server(
    settings: Settings | None = None, *, transport: httpx.AsyncBaseTransport | None = None
) -> MCPServer:
    settings = settings or Settings.from_env()
    domain_settings = ControllerSettings.model_validate(
        {name: getattr(settings, name) for name in ControllerSettings.model_fields}
    )
    register_boot("flamoris-generation-mcp")
    controller = GenerationController(domain_settings, transport=transport)

    @asynccontextmanager
    async def lifespan(server):
        try:
            yield None
        finally:
            await controller.close()

    server = MCPServer(
        "FLAMORIS Generation",
        version=__version__,
        lifespan=lifespan,
        middleware=[ProvenanceIngress(settings)],
    )
    server.controller = controller
    token = settings.controller_token.get_secret_value() if settings.controller_token else None
    api = HTTPAPI(controller, token)

    @server.custom_route(API_PATH + "/{operation}", methods=["POST"])
    async def internal(request: Request):
        return await api(request)

    @server.custom_route("/healthz", methods=["GET"])
    async def live(_request: Request) -> JSONResponse:
        return JSONResponse({"healthy": True})

    @server.tool(
        name="system.health",
        annotations=ToolAnnotations(
            **{"readOnlyHint": True, "destructiveHint": False, "openWorldHint": False}
        ),
    )
    async def health() -> dict[str, Any]:
        """Check this process and provider connectivity/queue availability."""
        try:
            result = await controller.invoke(
                "system.health", {}, context=CallerContext.external(current_provenance())
            )
            return result
        except (GenerationBusyError, ProviderError, ValueError) as exc:
            raise ToolError(str(exc)) from None
        except (OSError, TimeoutError, ControllerError):
            raise ToolError("Generation operation unavailable") from None

    @server.tool(
        name="capabilities.list",
        annotations=ToolAnnotations(
            **{"readOnlyHint": True, "destructiveHint": False, "openWorldHint": False}
        ),
    )
    async def list_capabilities() -> dict[str, Any]:
        """List provider-independent operations and current availability."""
        try:
            result = await controller.invoke(
                "capabilities.list", {}, context=CallerContext.external(current_provenance())
            )
            return result
        except (GenerationBusyError, ProviderError, ValueError) as exc:
            raise ToolError(str(exc)) from None
        except (OSError, TimeoutError, ControllerError):
            raise ToolError("Generation operation unavailable") from None

    @server.tool(
        name="capabilities.get",
        annotations=ToolAnnotations(
            **{"readOnlyHint": True, "destructiveHint": False, "openWorldHint": False}
        ),
    )
    async def get_capability(capability_id: str) -> dict[str, Any]:
        """Inspect one capability ID independently from provider transport details."""
        try:
            result = await controller.invoke(
                "capabilities.get",
                {"capability_id": capability_id},
                context=CallerContext.external(current_provenance()),
            )
            return result
        except (GenerationBusyError, ProviderError, ValueError) as exc:
            raise ToolError(str(exc)) from None
        except (OSError, TimeoutError, ControllerError):
            raise ToolError("Generation operation unavailable") from None

    async def trained(operation, arguments):
        try:
            return await controller.invoke(
                operation, arguments, context=CallerContext.external(current_provenance())
            )
        except ControllerError as exc:
            raise ToolError(exc.code) from None
        except (ValueError, OSError, TimeoutError, ProviderError):
            raise ToolError("Invalid or unavailable LoRA operation") from None

    @server.tool(
        name="loras.list",
        annotations=ToolAnnotations(
            read_only_hint=True, destructive_hint=False, open_world_hint=False
        ),
    )
    async def list_trained_loras(after: str | None = None) -> dict[str, Any]:
        """List authorized training receipts. Continue with next_cursor until null.

        For further training publish the suggested continuation_name separately
        with loras.register. The regular model_name and registered flag are independent.
        """
        return await trained("loras.list", {"after": after})

    @server.tool(
        name="loras.register",
        annotations=ToolAnnotations(
            read_only_hint=False,
            destructive_hint=False,
            idempotent_hint=True,
            open_world_hint=False,
        ),
    )
    async def register_trained_lora(
        job_id: Annotated[str, Field(pattern=r"^[a-f0-9]{32}$", max_length=32)],
        model_name: Annotated[str, Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_-]{0,95}\.safetensors$")],
        sha256: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$", max_length=64)],
    ) -> dict[str, Any]:
        """Publish an approved receipt to the shared LoRA catalog. Check ready before use.

        For continuation, use the exact continuation_name from loras.list as model_name.
        This publishes a separate shared copy and checks the training selector.
        """
        return await trained(
            "loras.register", {"job_id": job_id, "model_name": model_name, "sha256": sha256}
        )

    @server.tool(
        name="models.list",
        annotations=ToolAnnotations(
            **{"readOnlyHint": True, "destructiveHint": False, "openWorldHint": False}
        ),
    )
    async def list_models(kind: ModelKind | None = None) -> dict[str, Any]:
        """Scan installed model files, optionally filtered by kind."""
        try:
            result = await controller.invoke(
                "models.list", {"kind": kind}, context=CallerContext.external(current_provenance())
            )
            return result
        except (GenerationBusyError, ProviderError, ValueError) as exc:
            raise ToolError(str(exc)) from None
        except (OSError, TimeoutError, ControllerError):
            raise ToolError("Generation operation unavailable") from None

    @server.tool(
        name="models.get",
        annotations=ToolAnnotations(
            **{"readOnlyHint": True, "destructiveHint": False, "openWorldHint": False}
        ),
    )
    async def get_model(model_id: str) -> dict[str, Any]:
        """Inspect one kind:relative_filename ID from models.list."""
        try:
            result = await controller.invoke(
                "models.get",
                {"model_id": model_id},
                context=CallerContext.external(current_provenance()),
            )
            return result
        except (GenerationBusyError, ProviderError, ValueError) as exc:
            raise ToolError(str(exc)) from None
        except (OSError, TimeoutError, ControllerError):
            raise ToolError("Generation operation unavailable") from None

    @server.tool(
        name="workflows.list",
        annotations=ToolAnnotations(
            **{"readOnlyHint": True, "destructiveHint": False, "openWorldHint": False}
        ),
    )
    async def list_workflows() -> dict[str, Any]:
        """List known templates and workflow IDs (including saved recipes)."""
        try:
            result = await controller.invoke(
                "workflows.list", {}, context=CallerContext.external(current_provenance())
            )
            return result
        except (GenerationBusyError, ProviderError, ValueError) as exc:
            raise ToolError(str(exc)) from None
        except (OSError, TimeoutError, ControllerError):
            raise ToolError("Generation operation unavailable") from None

    @server.tool(
        name="comfy.register",
        annotations=ToolAnnotations(readOnlyHint=False, destructiveHint=False, openWorldHint=False),
    )
    async def register_comfy(
        name: str, graph: dict[str, Any], declaration: dict[str, Any] | None = None
    ) -> dict[str, Any]:
        """Register an immutable ComfyWorkFlow API graph with optional input/output declaration.

        Supports txt2img/img2img and reviewed IPAdapter appearance/style and
        ControlNet prepared-map profiles. Use declared image placeholders and
        supply their managed input IDs to workflows.build.
        Declaration v2 also supports bounded Wan I2V/FLF2V video with managed
        start/end images and MP4/H.264 output through video.generate.
        For opt-in LoRA training, use declaration {"profile":"lora-sheet-v1"}
        and graph with checkpoint, crops (1-32 total with x, y, side,
        caption and optional source 1-32, default 1), preview text and optional
        integer resolution (256, 512, 768 or 1024, default 256) for every
        crop after extraction in source pixels. Both previews stay 512 x 512.
        Optional training settings include steps (1-480, default 96),
        rank (1-4, default 2), seed (default 42). Build with sheet, sheet2
        through sheet32 for consecutive sources (8 MiB each, 128 MiB total).
        Use parameters from inputs.import_files only when complete is true.
        Each takes one managed input ID. Submitting trains and saves
        persistent weights. jobs.result returns a LoRA receipt and two previews.
        To continue from weights, set graph.existing_lora to the parent's
        continuation_name after explicit loras.register with that name and ready=true.
        Use the same signed owner with register permission, checkpoint and rank.
        steps counts additional work (1-480). The receipt includes total_steps.
        Omit existing_lora for fresh training. No optimizer state is restored.
        A declaration enables installed-node validation under operator policy.
        Registration does not prove GPU generation or output quality.
        """
        try:
            return await controller.invoke(
                "comfy.register",
                {"name": name, "graph": graph, "declaration": declaration},
                context=CallerContext.external(current_provenance()),
            )
        except (GenerationBusyError, ProviderError, ValueError) as exc:
            raise ToolError(str(exc)) from None
        except ControllerError as exc:
            raise _training_error(exc) from None
        except (OSError, TimeoutError):
            raise ToolError("Generation operation unavailable") from None

    @server.tool(
        name="comfy.get",
        annotations=ToolAnnotations(readOnlyHint=True, destructiveHint=False, openWorldHint=False),
    )
    async def get_comfy(definition_id: str) -> dict[str, Any]:
        """Get a registered ComfyWorkFlow descriptor and immutable content digest."""
        try:
            return await controller.invoke(
                "comfy.get",
                {"definition_id": definition_id},
                context=CallerContext.external(current_provenance()),
            )
        except (GenerationBusyError, ProviderError, ValueError) as exc:
            raise ToolError(str(exc)) from None
        except (OSError, TimeoutError, ControllerError):
            raise ToolError("Generation operation unavailable") from None

    @server.tool(
        name="workflows.build",
        annotations=ToolAnnotations(
            **{"readOnlyHint": False, "destructiveHint": False, "openWorldHint": False}
        ),
    )
    async def build_workflow(
        template: str,
        parameters: dict[str, Any],
        definition_version: int | None = None,
        definition_digest: str | None = None,
        require_ready: bool = False,
    ) -> dict[str, Any]:
        """Build a known template with validated parameters and return a workflow_id.

        For lora-sheet-v1, bind each registered source to one managed input ID
        in parameters (sheet for source 1, then sheet2 through sheet32 as needed).
        """
        try:
            result = await controller.invoke(
                "workflows.build",
                {
                    "template": template,
                    "parameters": parameters,
                    "definition_version": definition_version,
                    "definition_digest": definition_digest,
                    "require_ready": require_ready,
                },
                context=CallerContext.external(current_provenance()),
            )
            return result
        except (GenerationBusyError, ProviderError, ValueError) as exc:
            raise ToolError(str(exc)) from None
        except (OSError, TimeoutError, ControllerError):
            raise ToolError("Generation operation unavailable") from None

    @server.tool(
        name="workflows.save",
        annotations=ToolAnnotations(
            **{"readOnlyHint": False, "destructiveHint": True, "openWorldHint": False}
        ),
    )
    async def save_workflow(workflow_id: str) -> dict[str, Any]:
        """Persist the parameter recipe for reuse by workflow_id after restart."""
        try:
            result = await controller.invoke(
                "workflows.save",
                {"workflow_id": workflow_id},
                context=CallerContext.external(current_provenance()),
            )
            return result
        except (GenerationBusyError, ProviderError, ValueError) as exc:
            raise ToolError(str(exc)) from None
        except (OSError, TimeoutError, ControllerError):
            raise ToolError("Generation operation unavailable") from None

    @server.tool(
        name="jobs.submit",
        annotations=ToolAnnotations(
            **{"readOnlyHint": False, "destructiveHint": False, "openWorldHint": False}
        ),
    )
    async def submit_job(workflow_id: str) -> dict[str, Any]:
        """Submit one workflow when this process has no active generation."""
        try:
            result = await controller.invoke(
                "jobs.submit",
                {"workflow_id": workflow_id},
                context=CallerContext.external(current_provenance()),
            )
            return result
        except (GenerationBusyError, ProviderError, ValueError) as exc:
            raise ToolError(str(exc)) from None
        except ControllerError as exc:
            raise _training_error(exc) from None
        except (OSError, TimeoutError):
            raise ToolError("Generation operation unavailable") from None

    @server.tool(
        name="jobs.status",
        annotations=ToolAnnotations(
            **{"readOnlyHint": False, "destructiveHint": False, "openWorldHint": False}
        ),
    )
    async def job_status(job_id: str) -> dict[str, Any]:
        """Poll an exact job ID, or search signed jobs with recent[:state[:provider]].

        Examples: recent, recent:active, recent:unknown:gemini-omni, recent:completed:gemini.
        Returns at most 20 summaries without prompts, credentials or media.
        """
        try:
            result = await controller.invoke(
                "jobs.status",
                {"job_id": job_id},
                context=CallerContext.external(current_provenance()),
            )
            return result
        except (GenerationBusyError, ProviderError, ValueError) as exc:
            raise ToolError(str(exc)) from None
        except (OSError, TimeoutError, ControllerError):
            raise ToolError("Generation operation unavailable") from None

    @server.tool(
        name="jobs.result",
        annotations=ToolAnnotations(
            **{"readOnlyHint": False, "destructiveHint": False, "openWorldHint": False}
        ),
    )
    async def job_result(job_id: str) -> dict[str, Any]:
        """Return reproducibility metadata; download completed outputs to configured storage."""
        try:
            result = await controller.invoke(
                "jobs.result",
                {"job_id": job_id},
                context=CallerContext.external(current_provenance()),
            )
            return result
        except (GenerationBusyError, ProviderError, ValueError) as exc:
            raise ToolError(str(exc)) from None
        except (OSError, TimeoutError, ControllerError):
            raise ToolError("Generation operation unavailable") from None

    @server.tool(
        name="jobs.cancel",
        annotations=ToolAnnotations(
            **{"readOnlyHint": False, "destructiveHint": True, "openWorldHint": False}
        ),
    )
    async def cancel_job(job_id: str) -> dict[str, Any]:
        """Cancel queued work; targeted running interruption requires configured support.

        For an unacknowledged Omni wait, only after independent terminal verification
        use confirmed-completed:<id>, confirmed-failed:<id> or confirmed-cancelled:<id>.
        Never infer this from elapsed time. This closes a local wait only.
        """
        try:
            result = await controller.invoke(
                "jobs.cancel",
                {"job_id": job_id},
                context=CallerContext.external(current_provenance()),
            )
            return result
        except (GenerationBusyError, ProviderError, ValueError) as exc:
            raise ToolError(str(exc)) from None
        except (OSError, TimeoutError, ControllerError):
            raise ToolError("Generation operation unavailable") from None

    @server.tool(
        name="assets.list",
        annotations=ToolAnnotations(
            **{"readOnlyHint": False, "destructiveHint": False, "openWorldHint": False}
        ),
    )
    async def list_assets(job_id: str) -> dict[str, Any]:
        """List generated media assets belonging to one completed generation job."""
        try:
            result = await controller.invoke(
                "assets.list",
                {"job_id": job_id},
                context=CallerContext.external(current_provenance()),
            )
            return result
        except (GenerationBusyError, ProviderError, ValueError) as exc:
            raise ToolError(str(exc)) from None
        except (OSError, TimeoutError, ControllerError):
            raise ToolError("Generation operation unavailable") from None

    @server.tool(
        name="assets.delete",
        annotations=ToolAnnotations(
            **{"readOnlyHint": False, "destructiveHint": True, "openWorldHint": False}
        ),
    )
    async def delete_asset(asset_id: str) -> dict[str, Any]:
        """Delete one Hub-managed generated asset (not provider originals)."""
        try:
            result = await controller.invoke(
                "assets.delete",
                {"asset_id": asset_id},
                context=CallerContext.external(current_provenance()),
            )
            return result
        except (GenerationBusyError, ProviderError, ValueError) as exc:
            raise ToolError(str(exc)) from None
        except (OSError, TimeoutError, ControllerError):
            raise ToolError("Generation operation unavailable") from None

    @server.tool(
        name="assets.get",
        annotations=ToolAnnotations(
            **{"readOnlyHint": False, "destructiveHint": False, "openWorldHint": False}
        ),
    )
    async def get_asset(asset_id: str) -> Image:
        """Return one generated image asset as MCP-native binary media content."""
        try:
            result = await controller.invoke(
                "assets.get",
                {"asset_id": asset_id},
                context=CallerContext.external(current_provenance()),
            )
            return Image(data=result.data, format=result.format)
        except (GenerationBusyError, ProviderError, ValueError) as exc:
            raise ToolError(str(exc)) from None
        except (OSError, TimeoutError, ControllerError):
            raise ToolError("Generation operation unavailable") from None

    @server.tool(
        name="assets.prepare",
        annotations=ToolAnnotations(
            **{"readOnlyHint": False, "destructiveHint": False, "openWorldHint": False}
        ),
    )
    async def prepare_asset(asset_id: str) -> dict[str, Any]:
        """Materialize one asset for bounded transfer; return immutable content digest."""
        try:
            result = await controller.invoke(
                "assets.prepare",
                {"asset_id": asset_id},
                context=CallerContext.external(current_provenance()),
            )
            return result
        except (GenerationBusyError, ProviderError, ValueError) as exc:
            raise ToolError(str(exc)) from None
        except (OSError, TimeoutError, ControllerError):
            raise ToolError("Generation operation unavailable") from None

    @server.tool(
        name="assets.read",
        annotations=ToolAnnotations(
            **{"readOnlyHint": True, "destructiveHint": False, "openWorldHint": False}
        ),
    )
    async def read_asset(
        asset_id: str, sha256: str, offset: int, length: int = CHUNK_BYTES
    ) -> dict[str, Any]:
        """Read at most 256 KiB from a prepared asset at a retryable byte offset."""
        try:
            result = await controller.invoke(
                "assets.read",
                {"asset_id": asset_id, "sha256": sha256, "offset": offset, "length": length},
                context=CallerContext.external(current_provenance()),
            )
            return result
        except (GenerationBusyError, ProviderError, ValueError) as exc:
            raise ToolError(str(exc)) from None
        except (OSError, TimeoutError, ControllerError):
            raise ToolError("Generation operation unavailable") from None

    export_lock = asyncio.Lock()

    @server.tool(
        name="assets.exchange_dropbox",
        annotations=ToolAnnotations(
            read_only_hint=False, destructive_hint=False, idempotent_hint=True, open_world_hint=True
        ),
    )
    async def export_asset_to_dropbox(
        asset_id: Annotated[str, Field(pattern=ASSET_PATTERN)],
        sha256: Annotated[str, Field(pattern=DIGEST_PATTERN)],
        job_id: Annotated[str, Field(pattern=JOB_PATTERN)],
    ) -> dict[str, Any]:
        """Send one pinned owned asset to Files Dropbox exchange; reuse job_id to resume."""
        actor = current_provenance()

        async def invoke(operation, arguments):
            try:
                return await controller.invoke(
                    operation, arguments, context=CallerContext.external(actor)
                )
            except (GenerationBusyError, ProviderError, ControllerError, ValueError, OSError):
                raise ExportRejected("asset_unavailable") from None

        if export_lock.locked():
            raise ToolError("Files export busy; retain the same job_id")
        async with export_lock:
            try:
                return await export_asset(invoke, actor, asset_id, sha256, job_id)
            except (ExportRejected, ValueError, KeyError, TypeError, OSError, httpx.HTTPError):
                raise ToolError("Files export unavailable or outside allowed scope") from None

    @server.tool(
        name="inputs.create",
        annotations=ToolAnnotations(
            **{"readOnlyHint": False, "destructiveHint": False, "openWorldHint": False}
        ),
    )
    async def create_input(asset_id: str) -> dict[str, Any]:
        """Snapshot a generated image/audio asset as an immutable expiring input."""
        try:
            result = await controller.invoke(
                "inputs.create",
                {"asset_id": asset_id},
                context=CallerContext.external(current_provenance()),
            )
            return result
        except (GenerationBusyError, ProviderError, ValueError) as exc:
            raise ToolError(str(exc)) from None
        except (OSError, TimeoutError, ControllerError):
            raise ToolError("Generation operation unavailable") from None

    @server.tool(
        name="inputs.get",
        annotations=ToolAnnotations(
            **{"readOnlyHint": True, "destructiveHint": False, "openWorldHint": False}
        ),
    )
    async def get_input(input_id: str) -> dict[str, Any]:
        """Inspect managed input metadata; an ID is not a Studio ownership grant."""
        try:
            result = await controller.invoke(
                "inputs.get",
                {"input_id": input_id},
                context=CallerContext.external(current_provenance()),
            )
            return result
        except (GenerationBusyError, ProviderError, ValueError) as exc:
            raise ToolError(str(exc)) from None
        except (OSError, TimeoutError, ControllerError):
            raise ToolError("Generation operation unavailable") from None

    @server.tool(
        name="inputs.delete",
        annotations=ToolAnnotations(
            **{"readOnlyHint": False, "destructiveHint": True, "openWorldHint": False}
        ),
    )
    async def delete_input(input_id: str) -> dict[str, Any]:
        """Delete a managed snapshot unless a provider adapter is using it."""
        try:
            result = await controller.invoke(
                "inputs.delete",
                {"input_id": input_id},
                context=CallerContext.external(current_provenance()),
            )
            return result
        except (GenerationBusyError, ProviderError, ValueError) as exc:
            raise ToolError(str(exc)) from None
        except (OSError, TimeoutError, ControllerError):
            raise ToolError("Generation operation unavailable") from None

    @server.tool(
        name="inputs.import_files",
        annotations=ToolAnnotations(
            read_only_hint=False, destructive_hint=False, idempotent_hint=True, open_world_hint=True
        ),
    )
    async def import_file_inputs(
        batch_id: Annotated[str, Field(pattern=r"^[a-f0-9]{32}$", max_length=32)],
        sources: Annotated[
            list[dict[str, Any]],
            Field(
                min_length=1, max_length=32, json_schema_extra={"items": Source.model_json_schema()}
            ),
        ],
    ) -> dict[str, Any]:
        """Import 1–32 pinned Files images in order. Reuse the private batch ID to resume.

        Only use parameters for workflows.build when complete is true.
        """
        try:
            return await import_files(controller, current_provenance(), batch_id, sources)
        except (ValueError, TypeError, KeyError, OSError, RecursionError, httpx.HTTPError):
            raise ToolError("Files import unavailable or outside allowed scope") from None

    @server.tool(
        name="inputs.upload.begin",
        annotations=ToolAnnotations(
            read_only_hint=False,
            destructive_hint=False,
            idempotent_hint=True,
            open_world_hint=False,
        ),
    )
    async def begin_input_upload(
        upload_id: Annotated[str, Field(pattern=r"^[a-f0-9]{32}$", max_length=32)],
        mime_type: Literal["image/png", "image/jpeg", "image/webp", "audio/wav", "video/mp4"],
        size_bytes: Annotated[StrictInt, Field(ge=1, le=8 * 1024**2)],
        sha256: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$", max_length=64)],
    ) -> dict[str, Any]:
        """Reserve an 8 MiB image or reference WAV upload under a pre-recorded private UUID."""
        try:
            result = await controller.invoke(
                "inputs.upload.begin",
                {
                    "upload_id": upload_id,
                    "mime_type": mime_type,
                    "size_bytes": size_bytes,
                    "sha256": sha256,
                },
                context=CallerContext.external(current_provenance()),
            )
            return result
        except (ValueError, OSError, TimeoutError, ControllerError):
            raise ToolError("Media upload reservation unavailable or invalid") from None

    @server.tool(
        name="inputs.upload.write",
        annotations=ToolAnnotations(
            read_only_hint=False,
            destructive_hint=False,
            idempotent_hint=True,
            open_world_hint=False,
        ),
    )
    async def write_input_upload(
        upload_id: Annotated[str, Field(pattern=r"^[a-f0-9]{32}$", max_length=32)],
        offset: Annotated[StrictInt, Field(ge=0, lt=8 * 1024**2)],
        # The handler enforces this bound with a constant error: SDK validation
        # errors otherwise include a snippet of the private base64 argument.
        data_base64: Annotated[str, Field(json_schema_extra={"minLength": 1, "maxLength": 349528})],
        chunk_sha256: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$", max_length=64)],
    ) -> dict[str, Any]:
        """Write one ordered, digest-checked media chunk of at most 256 KiB."""
        try:
            result = await controller.invoke(
                "inputs.upload.write",
                {
                    "upload_id": upload_id,
                    "offset": offset,
                    "data_base64": data_base64,
                    "chunk_sha256": chunk_sha256,
                },
                context=CallerContext.external(current_provenance()),
            )
            return result
        except (ValueError, OSError, TimeoutError, ControllerError):
            raise ToolError("Media upload chunk unavailable or invalid") from None

    @server.tool(
        name="inputs.upload.finish",
        annotations=ToolAnnotations(
            read_only_hint=False,
            destructive_hint=False,
            idempotent_hint=True,
            open_world_hint=False,
        ),
    )
    async def finish_input_upload(
        upload_id: Annotated[str, Field(pattern=r"^[a-f0-9]{32}$", max_length=32)],
    ) -> dict[str, Any]:
        """Decode and publish one immutable expiring image or reference WAV."""
        try:
            result = await controller.invoke(
                "inputs.upload.finish",
                {"upload_id": upload_id},
                context=CallerContext.external(current_provenance()),
            )
            return result
        except (ValueError, OSError, TimeoutError, ControllerError):
            raise ToolError("Media upload publication unavailable or invalid") from None

    @server.tool(
        name="studio.media",
        annotations=ToolAnnotations(
            read_only_hint=False,
            destructive_hint=False,
            idempotent_hint=False,
            open_world_hint=True,
        ),
    )
    async def studio_media(
        action: Literal[
            "files", "save", "list", "get", "preview", "submit", "history", "result", "reuse"
        ],
        payload: dict[str, Any],
    ) -> dict[str, Any]:
        """Share Studio media by reference. Never pass bytes or Base64. files takes exactly
        root_id, path, revision, size_bytes and sha256 from a fresh local Files stat. Use an
        authorized folder, max 8 MiB PNG/JPEG/WebP/MP4. Verify returned hash and size. reuse
        takes assetId. Both return a Studio input id. save takes name and draft. Draft fields
        are kind (image or video), prompt, aspect, resolution, mode, images (ordered list of
        {id,name,role}). Image modes normal, edit, clean, reframe, layers support 1K/2K/4K and
        optional transparent. For edit/clean pass original then mask. Video modes text, start,
        frames, references, storyboard, motion, edit, extend need duration in seconds, 16:9 or
        9:16 and 360p/720p/1080p (default 1080p). Set clip {id,name} for motion/edit/extend.
        Optional silent
        boolean. Use 【name】 in prompt. Optional image role is 外見, 衣装, 背景,
        ポーズ, 構図, 画風, 小物, 開始,
        途中 or 終了. list and history take kind. get and preview take draft id as id. Preview
        returns final text, output_micro_usd range and digest. Only with explicit paid approval
        submit id, preview_digest and accept_google_charge=true. Never retry uncertain
        submission. result takes executionId and returns asset metadata.
        """
        from .media import delegate

        try:
            return await delegate(current_provenance(), action, payload)
        except Exception:
            raise ToolError(
                "Studio media unavailable or rejected. Check history before any further submission."
            ) from None

    return server


def main(argv: list[str] | None = None) -> None:
    from flamoris_update_core.admission import wait_for_admission

    parser = argparse.ArgumentParser(description="FLAMORIS generation MCP server")
    parser.add_argument("--transport", dest="mcp_transport", choices=("stdio", "streamable-http"))
    parser.add_argument("--host", dest="http_host", help="HTTP bind host (default: 127.0.0.1)")
    parser.add_argument("--port", dest="http_port", type=int, help="HTTP port (default: 8765)")
    parser.add_argument("--mcp-path", help="HTTP MCP path (default: /mcp)")
    args = parser.parse_args(argv)
    wait_for_admission("flamoris-generation-mcp")
    try:
        settings = Settings.from_env(**vars(args))
    except ValueError as exc:
        parser.error(str(exc))

    # Construct tools, stores and provider once, before selecting the transport.
    server = create_server(settings)
    if settings.mcp_transport == "stdio":
        server.run(transport="stdio")
    else:
        server.run(
            transport="streamable-http",
            host=settings.http_host,
            port=settings.http_port,
            streamable_http_path=settings.mcp_path,
        )


if __name__ == "__main__":
    main()
