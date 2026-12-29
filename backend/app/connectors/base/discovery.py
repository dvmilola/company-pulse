from typing import Protocol

from app.connectors.base.schemas import BulkPage, DiscoverPage, RawRecord


class Discoverable(Protocol):
    source_name: str

    async def discover(
        self, scope: dict[str, object], cursor: dict[str, object]
    ) -> DiscoverPage: ...


class BoundBulk(Protocol):
    def iter_rows(self, cursor: dict[str, object], limit: int) -> BulkPage: ...

    def row_to_raw(self, row: dict[str, object]) -> RawRecord: ...


class BulkSource(Protocol):
    source_name: str

    def bind(self, source_file: object) -> BoundBulk: ...
