import pytest

from multiai.settings import Settings


@pytest.mark.parametrize(('line', 'expected'), [('DEBUG="True"', 'True'), ('OTHER=1', '')])
def test_debug_is_read_from_env_file(tmp_path, monkeypatch, line, expected):
    monkeypatch.delenv('DEBUG', raising=False)
    env = tmp_path / '.env'
    env.write_text(line)
    assert Settings(_env_file=env).debug == expected  # pyright: ignore[reportCallIssue]


def test_default_theme_is_winter_and_can_be_set(tmp_path, monkeypatch):
    monkeypatch.delenv('MULTIAI_THEME', raising=False)
    env = tmp_path / '.env'
    env.write_text('')
    assert Settings(_env_file=env).theme == 'winter'  # pyright: ignore[reportCallIssue]
    env.write_text('MULTIAI_THEME="midnight"')
    assert Settings(_env_file=env).theme == 'midnight'  # pyright: ignore[reportCallIssue]
