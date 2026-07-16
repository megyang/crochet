from __future__ import annotations

from abc import ABC, abstractmethod
from threading import RLock
from uuid import UUID

from .schemas import PatternDraft, Project, ReconstructionGuide


class ProjectRepository(ABC):
    """Persistence seam; Postgres/Redis implementations can preserve this contract."""

    @abstractmethod
    def save_project(self, project: Project) -> Project: ...

    @abstractmethod
    def get_project(self, project_id: UUID) -> Project | None: ...

    @abstractmethod
    def save_draft(self, draft: PatternDraft) -> PatternDraft: ...

    @abstractmethod
    def save_guide(self, guide: ReconstructionGuide) -> ReconstructionGuide: ...

    @abstractmethod
    def get_idempotent(self, operation: str, key: str) -> object | None: ...

    @abstractmethod
    def save_idempotent(self, operation: str, key: str, value: object) -> None: ...


class InMemoryProjectRepository(ProjectRepository):
    def __init__(self) -> None:
        self._projects: dict[UUID, Project] = {}
        self._drafts: dict[UUID, PatternDraft] = {}
        self._guides: dict[UUID, ReconstructionGuide] = {}
        self._idempotency: dict[tuple[str, str], object] = {}
        self._lock = RLock()

    def save_project(self, project: Project) -> Project:
        with self._lock:
            self._projects[project.id] = project.model_copy(deep=True)
            return project

    def get_project(self, project_id: UUID) -> Project | None:
        with self._lock:
            value = self._projects.get(project_id)
            return value.model_copy(deep=True) if value else None

    def save_draft(self, draft: PatternDraft) -> PatternDraft:
        with self._lock:
            self._drafts[draft.id] = draft.model_copy(deep=True)
            return draft

    def save_guide(self, guide: ReconstructionGuide) -> ReconstructionGuide:
        with self._lock:
            self._guides[guide.id] = guide.model_copy(deep=True)
            return guide

    def get_idempotent(self, operation: str, key: str) -> object | None:
        with self._lock:
            return self._idempotency.get((operation, key))

    def save_idempotent(self, operation: str, key: str, value: object) -> None:
        with self._lock:
            self._idempotency[(operation, key)] = value
