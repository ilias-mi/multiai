"""Deployment configuration, read from `MULTIAI_*` environment variables.

Things a user changes while the app runs are stored by a repository instead (see `AppSettings`).
"""

from pathlib import Path
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix='MULTIAI_', env_file=ROOT / '.env', extra='ignore')

    # "subscription" goes through the local `claude` CLI; "api" uses ANTHROPIC_API_KEY.
    backend: Literal['subscription', 'api'] = 'subscription'
    host: str = '127.0.0.1'
    port: int = 8000
    allowed_hosts: str = 'localhost,127.0.0.1'
    catalog_dir: Path = ROOT  # Holds agents/, skills/, tools/ and mcp/.
    data_dir: Path = ROOT / 'data'  # App settings and conversations.
    allow_stdio_mcp: bool = True
    # Who is asking, for creation requests: a header set by an authenticating proxy, e.g. X-Forwarded-User.
    # Empty: everyone is the same local user. Set it only if that proxy is the only way in, or anyone can be anyone.
    user_header: str = ''
    compact_after_tokens: int = Field(default=400_000, ge=1000)  # Older chat messages become a summary.
    theme: str = 'winter'  # For browsers that have not picked one. The themes are in frontend/src/themes/.
    log_level: Literal['debug', 'info', 'warning', 'error'] = 'info'
    log_content: bool = False  # Include prompts, replies and tool data in traces.
    # DEBUG="True" shows token usage and LLM calls in the UI. A string, so that other values cannot stop the app.
    debug: str = Field(default='', validation_alias='DEBUG')
