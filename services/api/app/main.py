from __future__ import annotations

import hashlib
from datetime import UTC, datetime
from uuid import UUID

from fastapi import Depends, FastAPI, File, Form, Header, HTTPException, UploadFile, status
from fastapi.middleware.cors import CORSMiddleware

from .analyzer import AdditionalImage, GarmentAnalyzer, build_analyzer
from .catalog import get_stitch
from .config import Settings, get_settings
from .domain import generate_drop_shoulder, generate_reconstruction_guide
from .pattern_writer import PatternWriter, build_pattern_writer
from .repository import InMemoryProjectRepository, ProjectRepository
from .schemas import (
    ConfirmCustomRepeatRequest, ConfirmRegionRequest, DraftRequest, DraftResponse, Project,
    ProjectStatus, ReanalyzeRegionRequest, ReconstructionResponse, UploadMetadata,
)


def create_app(
    settings: Settings | None = None,
    repository: ProjectRepository | None = None,
    analyzer: GarmentAnalyzer | None = None,
    pattern_writer: PatternWriter | None = None,
) -> FastAPI:
    settings = settings or get_settings()
    repository = repository or InMemoryProjectRepository()
    analyzer = analyzer or build_analyzer(settings)
    pattern_writer = pattern_writer or build_pattern_writer(settings, analyzer)
    app = FastAPI(title=settings.app_name, version="0.1.0")
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.state.repository = repository
    app.state.analyzer = analyzer
    app.state.pattern_writer = pattern_writer
    app.state.uploads = {}

    def repo() -> ProjectRepository:
        return app.state.repository

    def require_project(project_id: UUID, store: ProjectRepository) -> Project:
        project = store.get_project(project_id)
        if not project:
            raise HTTPException(status_code=404, detail="project not found")
        return project

    def region_ready(region: object) -> bool:
        confirmed = getattr(region, "confirmed_stitch_id", None)
        interpretation = getattr(region, "custom_interpretation", None)
        repeat = getattr(region, "confirmed_custom_repeat_multiple", None)
        return bool(confirmed or (
            interpretation
            and interpretation.image_alignment in {"supported", "plausible"}
            and repeat
        ))

    @app.get("/healthz")
    def health() -> dict[str, str]:
        return {"status": "ok", "analysis_provider": settings.analysis_provider}

    app.add_api_route("/health", health, methods=["GET"], include_in_schema=False)

    @app.post("/api/v1/projects", response_model=Project, status_code=status.HTTP_201_CREATED)
    async def create_project(
        image: UploadFile | None = File(default=None),
        images: list[UploadFile] = File(default=[]),
        roles: list[str] = Form(default=[]),
        idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
        store: ProjectRepository = Depends(repo),
    ) -> Project:
        operation = "create_project"
        if idempotency_key:
            cached = store.get_idempotent(operation, idempotency_key)
            if isinstance(cached, Project):
                return cached
        incoming = list(images or ([] if image is None else [image]))
        if not incoming:
            raise HTTPException(status_code=422, detail="provide at least one image")
        if len(incoming) > 5:
            raise HTTPException(status_code=422, detail="a project supports at most five original images")
        allowed_roles = {"garment", "stitch_closeup", "seam", "neckline", "shaping", "other"}
        source_images: list[UploadMetadata] = []
        contents: dict[UUID, bytes] = {}
        for index, upload in enumerate(incoming):
            if not upload.content_type or not upload.content_type.startswith("image/"):
                raise HTTPException(status_code=415, detail="every upload must be an image")
            content = await upload.read(settings.max_upload_bytes + 1)
            if not content:
                raise HTTPException(status_code=422, detail="image is empty")
            if len(content) > settings.max_upload_bytes:
                raise HTTPException(status_code=413, detail="image exceeds upload limit")
            role = roles[index] if index < len(roles) else ("garment" if index == 0 else "stitch_closeup")
            if role not in allowed_roles:
                raise HTTPException(status_code=422, detail=f"unsupported image role: {role}")
            metadata = UploadMetadata(
                filename=upload.filename or f"upload-{index + 1}", content_type=upload.content_type,
                byte_size=len(content), sha256=hashlib.sha256(content).hexdigest(), role=role,
            )
            source_images.append(metadata)
            contents[metadata.id] = content
        project = Project(upload=source_images[0], source_images=source_images)
        app.state.uploads[project.id] = contents
        store.save_project(project)
        if idempotency_key:
            store.save_idempotent(operation, idempotency_key, project)
        return project

    @app.get("/api/v1/projects/{project_id}", response_model=Project)
    def get_project(project_id: UUID, store: ProjectRepository = Depends(repo)) -> Project:
        return require_project(project_id, store)

    @app.post("/api/v1/projects/{project_id}/analyze", response_model=Project)
    def analyze_project(
        project_id: UUID,
        idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
        store: ProjectRepository = Depends(repo),
    ) -> Project:
        operation = f"analyze:{project_id}"
        if idempotency_key:
            cached = store.get_idempotent(operation, idempotency_key)
            if isinstance(cached, Project):
                return cached
        project = require_project(project_id, store)
        contents = app.state.uploads.get(project_id)
        if not contents:
            raise HTTPException(status_code=410, detail="original upload is unavailable")
        primary = project.source_images[0] if project.source_images else project.upload
        content = contents.get(primary.id) if isinstance(contents, dict) else contents
        if content is None:
            raise HTTPException(status_code=410, detail="primary upload is unavailable")
        additional = [
            AdditionalImage(
                id=item.id, content=contents[item.id], content_type=item.content_type,
                filename=item.filename, role=item.role,
            )
            for item in project.source_images[1:]
            if isinstance(contents, dict) and item.id in contents
        ]
        project.status = ProjectStatus.ANALYZING
        store.save_project(project)
        try:
            project.analysis = app.state.analyzer.analyze(
                content, primary.content_type, primary.filename, primary.id, additional
            )
            project.status = ProjectStatus.NEEDS_CONFIRMATION
            project.updated_at = datetime.now(UTC)
            store.save_project(project)
        except Exception as exc:
            project.status, project.error = ProjectStatus.FAILED, str(exc)
            store.save_project(project)
            raise HTTPException(status_code=502, detail="analysis failed") from exc
        if idempotency_key:
            store.save_idempotent(operation, idempotency_key, project)
        return project

    @app.post("/api/v1/projects/{project_id}/regions/{region_id}/confirm", response_model=Project)
    def confirm_region(
        project_id: UUID, region_id: UUID, request: ConfirmRegionRequest,
        store: ProjectRepository = Depends(repo),
    ) -> Project:
        project = require_project(project_id, store)
        if not project.analysis:
            raise HTTPException(status_code=409, detail="analyze the project before confirming regions")
        region = next((item for item in project.analysis.regions if item.id == region_id), None)
        if not region:
            raise HTTPException(status_code=404, detail="region not found")
        if request.freeform_stitch_name:
            region.freeform_stitch_name = request.freeform_stitch_name
            region.confirmed_stitch_id = None
            region.custom_interpretation = None
            region.confirmed_custom_repeat_multiple = None
        else:
            canonical_id = request.canonical_stitch_id or ""
            if not get_stitch(canonical_id):
                raise HTTPException(status_code=422, detail="stitch is not in the curated catalog")
            if canonical_id not in {c.canonical_stitch_id for c in region.candidates}:
                raise HTTPException(status_code=422, detail="confirmation must select a ranked candidate")
            region.confirmed_stitch_id = canonical_id
            region.freeform_stitch_name = None
            region.custom_interpretation = None
            region.confirmed_custom_repeat_multiple = None
        if all(region_ready(item) for item in project.analysis.regions):
            project.status = ProjectStatus.READY_TO_DRAFT
        else:
            project.status = ProjectStatus.NEEDS_CONFIRMATION
        project.updated_at = datetime.now(UTC)
        store.save_project(project)
        return project

    @app.post("/api/v1/projects/{project_id}/regions/{region_id}/reanalyze", response_model=Project)
    def reanalyze_region(
        project_id: UUID, region_id: UUID, request: ReanalyzeRegionRequest,
        store: ProjectRepository = Depends(repo),
    ) -> Project:
        project = require_project(project_id, store)
        if not project.analysis:
            raise HTTPException(status_code=409, detail="analyze the project before re-checking regions")
        region = next((item for item in project.analysis.regions if item.id == region_id), None)
        if not region:
            raise HTTPException(status_code=404, detail="region not found")
        contents = app.state.uploads.get(project_id)
        if not contents:
            raise HTTPException(status_code=410, detail="original upload is unavailable")
        source = next(
            (item for item in project.source_images if item.id == region.source_image_id),
            project.upload,
        )
        content = contents.get(source.id) if isinstance(contents, dict) else contents
        if content is None:
            raise HTTPException(status_code=410, detail="region source image is unavailable")
        region.freeform_stitch_name = request.freeform_stitch_name
        region.confirmed_stitch_id = None
        region.confirmed_custom_repeat_multiple = None
        try:
            region.custom_interpretation = app.state.analyzer.reanalyze_region(
                content, source.content_type, source.filename,
                region, request.freeform_stitch_name,
            )
        except Exception as exc:
            raise HTTPException(status_code=502, detail="custom stitch re-check failed") from exc
        project.status = ProjectStatus.NEEDS_CONFIRMATION
        project.updated_at = datetime.now(UTC)
        store.save_project(project)
        return project

    @app.post("/api/v1/projects/{project_id}/regions/{region_id}/confirm-custom-repeat", response_model=Project)
    def confirm_custom_repeat(
        project_id: UUID, region_id: UUID, request: ConfirmCustomRepeatRequest,
        store: ProjectRepository = Depends(repo),
    ) -> Project:
        project = require_project(project_id, store)
        if not project.analysis:
            raise HTTPException(status_code=409, detail="analyze the project before confirming repeats")
        region = next((item for item in project.analysis.regions if item.id == region_id), None)
        if not region:
            raise HTTPException(status_code=404, detail="region not found")
        interpretation = region.custom_interpretation
        if not interpretation or interpretation.image_alignment not in {"supported", "plausible"}:
            raise HTTPException(status_code=409, detail="the image re-check does not support repeat confirmation")
        allowed = {option.repeat_multiple for option in interpretation.repeat_options}
        if request.repeat_multiple not in allowed:
            raise HTTPException(status_code=422, detail="select one of the proposed repeat spans")
        region.confirmed_custom_repeat_multiple = request.repeat_multiple
        if all(region_ready(item) for item in project.analysis.regions):
            project.status = ProjectStatus.READY_TO_DRAFT
        project.updated_at = datetime.now(UTC)
        store.save_project(project)
        return project

    @app.post("/api/v1/projects/{project_id}/draft", response_model=DraftResponse)
    def create_draft(
        project_id: UUID, request: DraftRequest,
        idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
        store: ProjectRepository = Depends(repo),
    ) -> DraftResponse:
        operation = f"draft:{project_id}"
        if idempotency_key:
            cached = store.get_idempotent(operation, idempotency_key)
            if isinstance(cached, DraftResponse):
                return cached
        project = require_project(project_id, store)
        draft, validation = generate_drop_shoulder(project, request)
        if draft:
            draft = app.state.pattern_writer.refine(draft, project)
        result = DraftResponse(draft=draft, validation=validation)
        if draft:
            store.save_draft(draft)
            project.revision_ids.append(draft.id)
            project.status = ProjectStatus.DRAFTED
            project.updated_at = datetime.now(UTC)
            store.save_project(project)
        if idempotency_key:
            store.save_idempotent(operation, idempotency_key, result)
        return result

    @app.post("/api/v1/projects/{project_id}/reconstruction", response_model=ReconstructionResponse)
    def create_reconstruction(
        project_id: UUID,
        idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
        store: ProjectRepository = Depends(repo),
    ) -> ReconstructionResponse:
        operation = f"reconstruction:{project_id}"
        if idempotency_key:
            cached = store.get_idempotent(operation, idempotency_key)
            if isinstance(cached, ReconstructionResponse):
                return cached
        project = require_project(project_id, store)
        if not project.analysis:
            raise HTTPException(status_code=409, detail="analyze the project before building a reconstruction guide")
        guide = generate_reconstruction_guide(project)
        guide = app.state.pattern_writer.reconstruct(guide, project)
        result = ReconstructionResponse(guide=guide)
        store.save_guide(guide)
        project.revision_ids.append(guide.id)
        project.updated_at = datetime.now(UTC)
        store.save_project(project)
        if idempotency_key:
            store.save_idempotent(operation, idempotency_key, result)
        return result

    return app


app = create_app()
