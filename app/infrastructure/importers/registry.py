"""Выбор парсера файла тренировки по расширению."""

from typing import Protocol

from app.application.dtos import ParsedWorkoutDTO
from app.domain.entities import WorkoutKind
from app.infrastructure.importers.common import invalid_file, unsupported_format
from app.infrastructure.importers.fit import parse_fit
from app.infrastructure.importers.gpx import parse_gpx
from app.infrastructure.importers.tcx import parse_tcx


class _Parser(Protocol):
    def __call__(
        self,
        content: bytes,
        *,
        kind_override: WorkoutKind | None,
    ) -> ParsedWorkoutDTO: ...


def file_extension(file_name: str) -> str:
    base_name = file_name.rsplit("/", 1)[-1].rsplit("\\", 1)[-1]
    if "." not in base_name:
        return ""
    return base_name.rsplit(".", 1)[-1].lower()


class WorkoutImportParserRegistry:
    """Порт `WorkoutFileParser`: выбор и вызов адаптера формата."""

    def parse(
        self,
        file_name: str,
        content: bytes,
        *,
        kind_override: WorkoutKind | None,
    ) -> ParsedWorkoutDTO:
        extension = file_extension(file_name)
        parsers: dict[str, _Parser] = {
            "gpx": parse_gpx,
            "tcx": parse_tcx,
            "fit": parse_fit,
        }
        parser = parsers.get(extension)
        if parser is None:
            raise unsupported_format()
        if not content:
            raise invalid_file("empty_file")
        return parser(content, kind_override=kind_override)
