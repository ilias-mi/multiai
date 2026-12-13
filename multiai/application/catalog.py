"""Rules for changing agents, skills, tools and MCP servers."""

import logging
from typing import Any

from pydantic import ValidationError

from ..domain import models
from ..domain.errors import Invalid, NotFound
from ..domain.ports import CatalogRepository, ToolSandbox

log = logging.getLogger(__name__)

MASK = '••••'
SECRET_FIELDS = ('env', 'headers')


def mask(item: models.Named) -> dict[str, Any]:
    """An item as the browser may see it: literal secrets are hidden, `${VAR}` references are not."""
    data = item.model_dump()
    if isinstance(item, models.McpServer):
        for name in SECRET_FIELDS:
            data[name] = {k: v if '${' in v else MASK for k, v in data[name].items()}
    return data


class CatalogService:
    def __init__(self, repository: CatalogRepository, sandbox: ToolSandbox, *, allow_stdio_mcp: bool):
        self.repository, self.sandbox, self.allow_stdio_mcp = repository, sandbox, allow_stdio_mcp

    async def snapshot(self) -> models.Catalog:
        """The catalog, without references to things that no longer exist."""
        catalog = await self.repository.snapshot()
        for agent in catalog.all(models.Kind.AGENT):
            for reference, kind in models.AGENT_REFERENCES.items():
                setattr(agent, reference, [n for n in getattr(agent, reference) if n in catalog.items[kind]])
        return catalog

    def parse(self, kind: models.Kind, data: dict[str, Any], catalog: models.Catalog) -> models.Named:
        """Validate untrusted data, restoring masked secrets and checking it may be used."""
        if kind == models.Kind.MCP and (stored := catalog.get(kind, str(data.get('name')))):
            data = dict(data)
            for name in SECRET_FIELDS:
                if isinstance(values := data.get(name), dict):
                    data[name] = {k: getattr(stored, name).get(k, '') if v == MASK else v for k, v in values.items()}
        try:
            item = models.MODEL_OF[kind].model_validate(data)
        except ValidationError as error:
            raise Invalid('; '.join(f'{".".join(map(str, e["loc"]))}: {e["msg"]}' for e in error.errors())) from error

        if kind == models.Kind.AGENT and item.name in models.RESERVED_AGENT_NAMES:
            raise Invalid(f'"{item.name}" is reserved')
        if isinstance(item, models.Agent):
            for reference, target in models.AGENT_REFERENCES.items():
                if missing := [n for n in getattr(item, reference) if catalog.get(target, n) is None]:
                    raise Invalid(f'Unknown {reference.replace("_", " ")}: {", ".join(missing)}')
        if isinstance(item, models.Tool) and (problem := self.sandbox.check(item)):
            raise Invalid(f'The code cannot run: {problem}')
        if isinstance(item, models.McpServer) and item.transport == 'stdio' and not self.allow_stdio_mcp:
            raise Invalid('Stdio MCP servers are switched off (MULTIAI_ALLOW_STDIO_MCP)')
        return item

    async def save(self, kind: models.Kind, data: dict[str, Any]) -> dict[str, Any]:
        item = self.parse(kind, data, await self.snapshot())
        await self.repository.save(kind, item)
        log.info('Saved %s %s', kind, item.name)
        return mask(item)

    async def delete(self, kind: models.Kind, name: str) -> None:
        if not await self.repository.delete(kind, name):
            raise NotFound(f'There is no {kind} "{name}"')
        log.info('Deleted %s %s', kind, name)
