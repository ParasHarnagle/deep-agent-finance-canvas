"""Configuration for the lc_workflows module."""

import os
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path


SKILLS_DIR = Path(__file__).parent / "skills"
HEARTBEAT_INTERVAL = 15  # seconds


@dataclass
class LCWorkflowSettings:
    model_id: str = "us.anthropic.claude-sonnet-4-5-20250929-v1:0"
    formatter_model_id: str = "global.anthropic.claude-haiku-4-5-20251001-v1:0"
    max_tool_calls: int = 15
    temperature: float = 0.1
    max_tokens: int = 16384
    formatter_max_tokens: int = 16384
    aws_region: str = field(
        default_factory=lambda: os.environ.get("AWS_REGION", "us-east-1")
    )
    heartbeat_interval: float = HEARTBEAT_INTERVAL
    backend_url: str = field(
        default_factory=lambda: os.environ.get(
            "LC_WF_BACKEND_URL", "http://localhost:8000"
        )
    )


@lru_cache()
def get_lc_settings() -> LCWorkflowSettings:
    return LCWorkflowSettings()


def get_skill_path(skill_name: str) -> str:
    """Return absolute path to a skill directory."""
    return str(SKILLS_DIR / skill_name)
