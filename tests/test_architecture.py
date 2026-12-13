"""Dependencies point inwards: domain <- application <- infrastructure, api <- bootstrap."""

import ast
from pathlib import Path

import pytest

PACKAGE = Path(__file__).parent.parent / 'multiai'
FORBIDDEN = {
    'domain': {'application', 'infrastructure', 'api', 'bootstrap', 'fastapi'},
    'application': {'infrastructure', 'api', 'bootstrap', 'fastapi'},
    'infrastructure': {'api', 'bootstrap', 'fastapi'},
    'api': {'infrastructure'},
}


@pytest.mark.parametrize('layer', FORBIDDEN)
def test_layer_imports(layer):
    for path in (PACKAGE / layer).rglob('*.py'):
        for node in ast.walk(ast.parse(path.read_text())):
            names = []
            if isinstance(node, ast.ImportFrom):
                names = [*(node.module or '').split('.'), *(a.name for a in node.names)]
            elif isinstance(node, ast.Import):
                names = [part for a in node.names for part in a.name.split('.')]
            assert not (bad := FORBIDDEN[layer] & set(names)), f'{path.relative_to(PACKAGE)} imports {bad}'
