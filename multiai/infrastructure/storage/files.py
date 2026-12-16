"""Repositories backed by files. A database would implement the same ports next to this module.

Catalog entries are Markdown with YAML frontmatter, easy to edit by hand and to keep in git:
`agents/<name>.md`, `skills/<name>/SKILL.md`, `tools/<name>.md` (the body is the code), `mcp/<name>.md`.
"""

import logging
import os
import re
from datetime import UTC, datetime
from pathlib import Path

import yaml

from ...domain import models
from ...domain.errors import Invalid

log = logging.getLogger(__name__)

# Per kind: file path, and the field that is stored as the Markdown body.
LAYOUT: dict[models.Kind, tuple[str, str | None]] = {
    models.Kind.AGENT: ('agents/{name}.md', 'instructions'),
    models.Kind.SKILL: ('skills/{name}/SKILL.md', 'instructions'),
    models.Kind.TOOL: ('tools/{name}.md', 'code'),
    models.Kind.MCP: ('mcp/{name}.md', None),
}


def _write(path: Path, text: str) -> None:
    """Replace the file in one step, so a crash cannot leave half of it."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f'.{path.name}.tmp')
    temporary.write_text(text, encoding='utf-8')
    os.replace(temporary, path)


class FileCatalogRepository:
    def __init__(self, root: Path):
        self.root = root

    def _path(self, kind: models.Kind, name: str) -> Path:
        if not re.fullmatch(models.NAME_PATTERN, name):  # Also keeps paths inside `root`.
            raise Invalid(f'Invalid name: {name!r}')
        return self.root / LAYOUT[kind][0].format(name=name)

    async def snapshot(self) -> models.Catalog:
        catalog = models.Catalog()
        for kind, (pattern, body_field) in LAYOUT.items():
            for path in sorted(self.root.glob(pattern.format(name='*'))):
                try:
                    _, frontmatter, body = path.read_text(encoding='utf-8').split('---\n', 2)
                    data = yaml.safe_load(frontmatter)
                    if body_field:
                        data[body_field] = body.strip()
                    item = models.MODEL_OF[kind].model_validate(data)
                except (ValueError, TypeError, yaml.YAMLError) as error:
                    log.warning('Skipping invalid file %s: %s', path, error)
                    continue
                catalog.items[kind][item.name] = item
        return catalog

    async def save(self, kind: models.Kind, item: models.Named) -> None:
        data = item.model_dump()
        body_field = LAYOUT[kind][1]
        body = str(data.pop(body_field)).strip() if body_field else ''
        frontmatter = yaml.safe_dump(data, sort_keys=False, allow_unicode=True)
        _write(self._path(kind, item.name), f'---\n{frontmatter}---\n{body}\n')

    async def delete(self, kind: models.Kind, name: str) -> bool:
        path = self._path(kind, name)
        if not path.is_file():
            return False
        path.unlink()
        if kind == models.Kind.SKILL and not any(path.parent.iterdir()):
            path.parent.rmdir()
        return True


class FileSettingsRepository:
    def __init__(self, path: Path):
        self.path = path

    async def get(self) -> models.AppSettings:
        if not self.path.is_file():
            return models.AppSettings()
        return models.AppSettings.model_validate_json(self.path.read_text(encoding='utf-8'))

    async def save(self, settings: models.AppSettings) -> None:
        _write(self.path, settings.model_dump_json(indent=2))


class FileRequestRepository:
    """One JSON file per creation request."""

    def __init__(self, directory: Path):
        self.directory = directory

    def _path(self, id: str) -> Path:
        if not re.fullmatch(r'[a-f0-9]{32}', id):
            raise Invalid('Invalid request id')
        return self.directory / f'{id}.json'

    def _all(self) -> list[models.CreationRequest]:
        found = []
        for path in self.directory.glob('*.json'):
            try:
                found.append(models.CreationRequest.model_validate_json(path.read_text(encoding='utf-8')))
            except ValueError as error:
                log.warning('Skipping invalid file %s: %s', path, error)
        return sorted(found, key=lambda r: r.created_at, reverse=True)

    async def get(self, id: str) -> models.CreationRequest | None:
        path = self._path(id)
        return models.CreationRequest.model_validate_json(path.read_text(encoding='utf-8')) if path.is_file() else None

    async def save(self, request: models.CreationRequest) -> None:
        _write(self._path(request.id), request.model_dump_json())

    async def of(self, requester: str) -> list[models.CreationRequest]:
        return [r for r in self._all() if r.requester == requester]

    async def active(self) -> list[models.CreationRequest]:
        return [r for r in self._all() if r.status in models.ACTIVE]


class FileConversationRepository:
    """One JSON file per conversation."""

    def __init__(self, directory: Path):
        self.directory = directory

    def _path(self, id: str) -> Path:
        if not re.fullmatch(r'[A-Za-z0-9-]{1,64}', id):
            raise Invalid('A conversation id has 1 to 64 letters, digits or dashes')
        return self.directory / f'{id}.json'

    def _load(self, path: Path) -> models.Conversation:
        return models.Conversation.model_validate_json(path.read_text(encoding='utf-8'))

    async def recent(self) -> list[models.Conversation]:
        found = []
        for path in self.directory.glob('*.json'):
            try:
                found.append(self._load(path).model_copy(update={'messages': [], 'summary': ''}))
            except ValueError as error:
                log.warning('Skipping invalid file %s: %s', path, error)
        return sorted(found, key=lambda c: c.updated_at, reverse=True)

    async def get(self, id: str) -> models.Conversation | None:
        path = self._path(id)
        return self._load(path) if path.is_file() else None

    async def append(self, id: str, messages: list[models.ChatMessage]) -> None:
        conversation = await self.get(id) or models.Conversation(
            id=id, title=' '.join(messages[0].content.split())[:80], updated_at=datetime.now(UTC)
        )
        conversation.messages += messages
        conversation.updated_at = datetime.now(UTC)
        _write(self._path(id), conversation.model_dump_json())

    async def move(self, id: str, folder: str) -> bool:
        conversation = await self.get(id)
        if not conversation:
            return False
        conversation.folder = folder
        _write(self._path(id), conversation.model_dump_json())
        return True

    async def compact(self, id: str, summary: str, summarized: int) -> None:
        if conversation := await self.get(id):
            conversation.summary, conversation.summarized = summary, summarized
            _write(self._path(id), conversation.model_dump_json())

    async def delete(self, id: str) -> bool:
        path = self._path(id)
        if not path.is_file():
            return False
        path.unlink()
        return True

    async def delete_all(self) -> None:
        for path in self.directory.glob('*.json'):
            path.unlink(missing_ok=True)
