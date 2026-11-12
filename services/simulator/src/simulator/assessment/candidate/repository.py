"""Formal candidate repository interface and persistence boundary for Gate G6."""

from __future__ import annotations

from typing import Any, Protocol, runtime_checkable

from simulator.assessment.candidate.models import CandidateSite, LandingFootprint


@runtime_checkable
class CandidateRepository(Protocol):
    """Protocol defining the repository contract for candidate lunar landing sites.

    Architectural Boundary Note:
    The default implementation `CandidateSiteManager` provides a thread-safe, in-memory repository
    tailored for synchronous evaluations, ephemeral simulation workflows, and testing.
    Durable production deployments (e.g. SQLite, PostgreSQL, or versioned blob storage)
    can implement this protocol without altering any assessment or comparison domain logic.
    """

    def create_candidate(
        self,
        candidate_id: str,
        name: str,
        latitude_deg: float,
        longitude_deg: float,
        footprint: LandingFootprint,
        terrain_dataset_id: str,
        simulation_reference: str | None = None,
        description: str = "",
        coordinate_frame: str = "MOON_ME",
        metadata: dict[str, Any] | None = None,
    ) -> CandidateSite:
        """Register a new candidate site for mission assessment."""
        ...

    def get_candidate(self, candidate_id: str) -> CandidateSite | None:
        """Retrieve candidate site by ID."""
        ...

    def update_candidate(
        self,
        candidate_id: str,
        name: str | None = None,
        description: str | None = None,
        latitude_deg: float | None = None,
        longitude_deg: float | None = None,
        footprint: LandingFootprint | None = None,
        terrain_dataset_id: str | None = None,
        simulation_reference: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> CandidateSite:
        """Update candidate metadata or physical inputs."""
        ...

    def archive_candidate(self, candidate_id: str) -> CandidateSite:
        """Archive a candidate site without destroying its historical records."""
        ...

    def list_candidates(self, include_archived: bool = False) -> tuple[CandidateSite, ...]:
        """List all registered candidate sites."""
        ...

    def is_assessment_invalidated(self, candidate_id: str) -> bool:
        """Check whether previous assessments for this candidate have been invalidated."""
        ...

    def acknowledge_assessment_refresh(self, candidate_id: str) -> None:
        """Clear invalidated status following a fresh assessment."""
        ...
