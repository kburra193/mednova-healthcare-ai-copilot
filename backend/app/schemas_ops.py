"""Request bodies for the prediction-persistence and review endpoints (strict: unknown fields are rejected)."""
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from app.ml.schemas import DenialRiskRequest

Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=1000)]
ActorId = Annotated[str, StringConstraints(pattern=r"^[a-z]+_\d{2}$", max_length=32)]


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class SavePredictionRequest(_Strict):
    input: DenialRiskRequest
    claim_id: Annotated[str | None, StringConstraints(pattern=r"^CLM-\d{4,12}$")] = None
    idempotency_key: Annotated[str, StringConstraints(min_length=8, max_length=64, pattern=r"^[A-Za-z0-9_.:-]+$")]


class CreateReviewRequest(_Strict):
    prediction_run_id: Annotated[str, StringConstraints(min_length=36, max_length=36)]
    actor_id: ActorId
    comment: Text | None = None


class EnqueueRequest(_Strict):
    actor_id: ActorId
    limit: Annotated[int, Field(ge=1, le=200)] = 100


class StatusChangeRequest(_Strict):
    expected_version: Annotated[int, Field(ge=1)]
    actor_id: ActorId
    new_status: Literal["PENDING", "APPROVED", "REJECTED", "NEEDS_REVIEW"]
    reason: Text = Field(description="Required: why the analyst made this decision")


class AssignmentRequest(_Strict):
    expected_version: Annotated[int, Field(ge=1)]
    actor_id: ActorId
    assignee_id: ActorId | None = Field(description="Synthetic analyst id, or null to unassign")
    comment: Text | None = None


class CommentRequest(_Strict):
    expected_version: Annotated[int, Field(ge=1)]
    actor_id: ActorId
    comment: Text
