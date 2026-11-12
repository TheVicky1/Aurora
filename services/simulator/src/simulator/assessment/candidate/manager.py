"""Candidate site lifecycle and repository management for Project Aurora Gate G6."""

from __future__ import annotations

from datetime import UTC, datetime
from threading import Lock
from typing import Any

from simulator.assessment.candidate.models import CandidateSite, LandingFootprint
from simulator.assessment.candidate.repository import CandidateRepository


class CandidateSiteManager(CandidateRepository):
    """Thread-safe in-memory candidate repository implementing CandidateRepository."""

    def __init__(self) -> None:
        self._candidates: dict[str, CandidateSite] = {}
        self._invalidated_assessment_ids: set[str] = set()
        self._lock = Lock()

    def create(self, *args: Any, **kwargs: Any) -> CandidateSite:
        """Alias for create_candidate."""
        return self.create_candidate(*args, **kwargs)

    def get(self, candidate_id: str) -> CandidateSite | None:
        """Alias for get_candidate."""
        return self.get_candidate(candidate_id)

    def update(self, *args: Any, **kwargs: Any) -> CandidateSite:
        """Alias for update_candidate."""
        return self.update_candidate(*args, **kwargs)

    def archive(self, candidate_id: str) -> CandidateSite:
        """Alias for archive_candidate."""
        return self.archive_candidate(candidate_id)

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
        now = datetime.now(UTC).isoformat()
        site = CandidateSite(
            candidate_id=candidate_id,
            name=name,
            description=description,
            latitude_deg=latitude_deg,
            longitude_deg=longitude_deg,
            coordinate_frame=coordinate_frame,
            footprint=footprint,
            terrain_dataset_id=terrain_dataset_id,
            simulation_reference=simulation_reference,
            scientific_version=1,
            record_version=1,
            version=1,
            is_archived=False,
            created_at_utc=now,
            updated_at_utc=now,
            metadata=metadata or {},
        )
        with self._lock:
            if candidate_id in self._candidates:
                raise ValueError(f"Candidate site with id '{candidate_id}' already exists.")
            self._candidates[candidate_id] = site
        return site

    def get_candidate(self, candidate_id: str) -> CandidateSite | None:
        """Retrieve candidate site by ID."""
        with self._lock:
            return self._candidates.get(candidate_id)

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
        """Update candidate coordinates/footprint, bumping version and invalidating assessments."""
        with self._lock:
            existing = self._candidates.get(candidate_id)
            if existing is None:
                raise KeyError(f"Candidate site '{candidate_id}' not found.")
            if existing.is_archived:
                raise ValueError(f"Cannot update archived candidate site '{candidate_id}'.")

            # Check if scientific inputs changed
            coords_changed = (
                latitude_deg is not None and latitude_deg != existing.latitude_deg
            ) or (longitude_deg is not None and longitude_deg != existing.longitude_deg)
            footprint_changed = footprint is not None and footprint != existing.footprint
            data_changed = (
                terrain_dataset_id is not None and terrain_dataset_id != existing.terrain_dataset_id
            ) or (
                simulation_reference is not None
                and simulation_reference != existing.simulation_reference
            )

            scientific_inputs_changed = coords_changed or footprint_changed or data_changed
            if scientific_inputs_changed:
                self._invalidated_assessment_ids.add(candidate_id)
                new_scientific_version = existing.scientific_version + 1
            else:
                new_scientific_version = existing.scientific_version

            new_record_version = existing.record_version + 1

            now = datetime.now(UTC).isoformat()
            updated = CandidateSite(
                candidate_id=existing.candidate_id,
                name=name if name is not None else existing.name,
                description=description if description is not None else existing.description,
                latitude_deg=latitude_deg if latitude_deg is not None else existing.latitude_deg,
                longitude_deg=longitude_deg
                if longitude_deg is not None
                else existing.longitude_deg,
                coordinate_frame=existing.coordinate_frame,
                footprint=footprint if footprint is not None else existing.footprint,
                terrain_dataset_id=(
                    terrain_dataset_id
                    if terrain_dataset_id is not None
                    else existing.terrain_dataset_id
                ),
                simulation_reference=(
                    simulation_reference
                    if simulation_reference is not None
                    else existing.simulation_reference
                ),
                scientific_version=new_scientific_version,
                record_version=new_record_version,
                version=new_scientific_version,
                is_archived=existing.is_archived,
                created_at_utc=existing.created_at_utc,
                updated_at_utc=now,
                metadata=metadata if metadata is not None else existing.metadata,
            )
            self._candidates[candidate_id] = updated
            return updated

    def archive_candidate(self, candidate_id: str) -> CandidateSite:
        """Archive a candidate site without destroying its historical records."""
        with self._lock:
            existing = self._candidates.get(candidate_id)
            if existing is None:
                raise KeyError(f"Candidate site '{candidate_id}' not found.")
            archived = CandidateSite(
                candidate_id=existing.candidate_id,
                name=existing.name,
                description=existing.description,
                latitude_deg=existing.latitude_deg,
                longitude_deg=existing.longitude_deg,
                coordinate_frame=existing.coordinate_frame,
                footprint=existing.footprint,
                terrain_dataset_id=existing.terrain_dataset_id,
                simulation_reference=existing.simulation_reference,
                scientific_version=existing.scientific_version,
                record_version=existing.record_version + 1,
                version=existing.scientific_version,
                is_archived=True,
                created_at_utc=existing.created_at_utc,
                updated_at_utc=datetime.now(UTC).isoformat(),
                metadata=existing.metadata,
            )
            self._candidates[candidate_id] = archived
            return archived
            self._candidates[candidate_id] = archived
            return archived

    def list_candidates(self, include_archived: bool = False) -> tuple[CandidateSite, ...]:
        """List all registered candidate sites."""
        with self._lock:
            return tuple(
                s for s in self._candidates.values() if include_archived or not s.is_archived
            )

    def is_assessment_invalidated(self, candidate_id: str) -> bool:
        """Check whether previous assessments for this candidate have been invalidated."""
        with self._lock:
            return candidate_id in self._invalidated_assessment_ids

    def acknowledge_assessment_refresh(self, candidate_id: str) -> None:
        """Clear invalidated status following a fresh assessment."""
        with self._lock:
            self._invalidated_assessment_ids.discard(candidate_id)

    def clear_invalidation(self, candidate_id: str) -> None:
        """Alias for acknowledge_assessment_refresh."""
        self.acknowledge_assessment_refresh(candidate_id)
