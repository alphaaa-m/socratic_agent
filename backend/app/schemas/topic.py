from datetime import datetime
from uuid import UUID

from app.schemas.common import ORMModel


class TopicResponse(ORMModel):
    id: UUID
    subject_id: UUID
    name: str
    description: str | None
    created_at: datetime
