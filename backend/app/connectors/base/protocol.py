from typing import Protocol

from app.connectors.base.schemas import (
    NormalizedCompany,
    RawRecord,
    SearchHit,
    SourceInfo,
)


class Connector(Protocol):
    source_name: str

    def source_info(self) -> SourceInfo: ...

    async def search(self, query: str, limit: int = 10) -> list[SearchHit]: ...

    async def fetch(self, external_id: str) -> RawRecord: ...

    def normalize(self, record: RawRecord) -> NormalizedCompany: ...
