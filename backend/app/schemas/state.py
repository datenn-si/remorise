from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

Emotion = Literal[
    "neutral",
    "happy",
    "sad",
    "angry",
    "embarrassed",
    "surprised",
    "anxious",
    "affectionate",
    "puzzled",
]


class EmotionAnalysis(BaseModel):
    primary: Emotion
    intensity: float = Field(ge=0.0, le=1.0)
    secondary: Emotion | None = None
    secondary_intensity: float = Field(default=0.0, ge=0.0, le=1.0)
    mood: str = Field(min_length=1, max_length=100)


class AffinityAnalysis(BaseModel):
    delta: int = Field(strict=True, ge=-100, le=100)
    reason: str = Field(default="", max_length=1_000)


class StateAnalysis(BaseModel):
    model_config = ConfigDict(extra="forbid")

    emotion: EmotionAnalysis
    affinity: AffinityAnalysis


class CharacterStateResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    emotion: Emotion
    intensity: float = Field(ge=0.0, le=1.0)
    secondary_emotion: Emotion | None
    secondary_intensity: float = Field(ge=0.0, le=1.0)
    mood: str
    affinity: int
    last_emotion_update: datetime
    updated_at: datetime


class CharacterStateUpdate(BaseModel):
    emotion: Emotion | None = None
    intensity: float | None = Field(default=None, ge=0.0, le=1.0)
    secondary_emotion: Emotion | None = None
    secondary_intensity: float | None = Field(default=None, ge=0.0, le=1.0)
    mood: str | None = Field(default=None, min_length=1, max_length=100)
    affinity: int | None = Field(default=None, ge=0, le=200)

    @model_validator(mode="after")
    def reject_null_on_required_columns(self) -> "CharacterStateUpdate":
        # None is also the default for an omitted field. Only a field the
        # client actually sent may be null, and the NOT NULL columns cannot
        # store that. secondary_emotion is nullable, so null clears it.
        present_nulls = [
            name
            for name in ("emotion", "intensity", "secondary_intensity", "mood", "affinity")
            if name in self.model_fields_set and getattr(self, name) is None
        ]
        if present_nulls:
            raise ValueError("null is not allowed for " + ", ".join(present_nulls))
        return self
