from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv


PROJECT_ROOT = Path(__file__).resolve().parent.parent
ENV_FILE = PROJECT_ROOT / ".env"


def load_environment(*, override: bool = False) -> None:
    load_dotenv(ENV_FILE, override=override)


load_environment()


def env_flag(name: str, default: bool = False) -> bool:
    raw_value = os.getenv(name)
    if raw_value is None:
        return default
    return raw_value.strip().lower() in {"1", "true", "yes", "on"}


@dataclass(slots=True)
class Settings:
    api_key: str | None
    base_url: str
    bootstrap_model: str
    primary_model: str
    council_model: str
    stream_model: str
    json_fallback_model: str
    language: str
    request_timeout: float
    request_retries: int
    use_mock: bool
    autosave_path: Path

    @classmethod
    def from_env(cls, *, force_mock: bool = False) -> "Settings":
        save_dir = PROJECT_ROOT / "saves"
        save_dir.mkdir(parents=True, exist_ok=True)
        api_key = os.getenv("DEEPSEEK_API_KEY")
        council_model = os.getenv("DEEPSEEK_FAST_MODEL", "deepseek-chat")
        primary_model = os.getenv("DEEPSEEK_MODEL", "deepseek-reasoner")
        stream_model = os.getenv("DEEPSEEK_STREAM_MODEL", "deepseek-chat")
        return cls(
            api_key=api_key,
            base_url=os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com"),
            bootstrap_model=os.getenv("DEEPSEEK_BOOTSTRAP_MODEL", council_model),
            primary_model=primary_model,
            council_model=council_model,
            stream_model=stream_model,
            json_fallback_model=os.getenv("DEEPSEEK_JSON_FALLBACK_MODEL", "deepseek-chat"),
            language=os.getenv("GAME_LANGUAGE", "ru"),
            request_timeout=float(os.getenv("REQUEST_TIMEOUT", "25")),
            request_retries=max(1, int(os.getenv("DEEPSEEK_RETRIES", "1"))),
            use_mock=force_mock or env_flag("USE_MOCK_LLM", False),
            autosave_path=save_dir / "last_session.json",
        )

    @property
    def deepseek_enabled(self) -> bool:
        return bool(self.api_key) and not self.use_mock


def update_env_file(values: dict[str, str]) -> None:
    existing_lines: list[str] = []
    if ENV_FILE.exists():
        existing_lines = ENV_FILE.read_text(encoding="utf-8").splitlines()

    remaining = dict(values)
    updated_lines: list[str] = []
    for line in existing_lines:
        stripped = line.strip()
        replaced = False
        for key, value in list(remaining.items()):
            if stripped.startswith(f"{key}="):
                safe_value = value.replace("\\", "\\\\").replace('"', '\\"')
                updated_lines.append(f'{key}="{safe_value}"')
                remaining.pop(key)
                replaced = True
                break
        if not replaced:
            updated_lines.append(line)

    for key, value in remaining.items():
        safe_value = value.replace("\\", "\\\\").replace('"', '\\"')
        updated_lines.append(f'{key}="{safe_value}"')

    ENV_FILE.write_text("\n".join(updated_lines).strip() + "\n", encoding="utf-8")
    for key, value in values.items():
        os.environ[key] = value
    load_environment(override=True)


def save_api_key(api_key: str) -> None:
    update_env_file(
        {
            "DEEPSEEK_API_KEY": api_key.strip(),
            "USE_MOCK_LLM": "false",
        }
    )


def set_mock_mode(enabled: bool) -> None:
    update_env_file({"USE_MOCK_LLM": "true" if enabled else "false"})
