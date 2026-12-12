from uuid import UUID

from sqlalchemy.orm import Session

from app.models.refresh_session import RefreshSession


class RefreshSessionRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def add(self, family: RefreshSession) -> None:
        self.session.add(family)

    def lock(self, family_id: UUID) -> RefreshSession | None:
        return self.session.get(RefreshSession, family_id, with_for_update=True)

    def revoke(self, family: RefreshSession) -> None:
        self.session.delete(family)
