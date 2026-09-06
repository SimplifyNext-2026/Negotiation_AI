import os
from pathlib import Path

from dotenv import dotenv_values
from pydantic import BaseModel, Field


class Settings(BaseModel):
    project_root: Path = Path(__file__).resolve().parents[2]
    data_dir: Path = project_root / "data"
    database_path: Path = data_dir / "negotiation_ai.sqlite3"
    default_csv: str = "approved_listings.csv"
    demo_replies: str = "demo_replies.json"
    simulator_response_delay_ms: int | None = Field(default=None, ge=0)
    max_negotiation_rounds: int = Field(default=5, ge=1, le=50)
    anthropic_api_key: str | None = None
    anthropic_model: str = "claude-haiku-4-5-20251001"
    # Choosing a number inside fixed constraints is a small structured call,
    # and it sits in the negotiation loop where latency is visible.
    anthropic_strategy_model: str = "claude-haiku-4-5-20251001"
    anthropic_max_tokens: int = 4096
    mock_listings_path: Path = project_root / "backend" / "data" / "listings.json"
    cors_allowed_origins: list[str] = [
        "http://localhost:3000",
        "http://127.0.0.1:3000",
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ]

    @classmethod
    def from_env(cls) -> "Settings":
        project_root = Path(__file__).resolve().parents[2]
        file_values = dotenv_values(project_root / ".env")

        def configured(name: str, default: str | None = None) -> str | None:
            environment_value = os.getenv(name)
            if environment_value is not None:
                return environment_value
            file_value = file_values.get(name)
            return str(file_value) if file_value is not None else default

        configured_listings_path = configured("LISTINGS_PATH")
        configured_database_path = configured("DATABASE_PATH")
        configured_origins = configured(
            "CORS_ALLOWED_ORIGINS",
            "http://localhost:3000,http://127.0.0.1:3000,http://localhost:5173,http://127.0.0.1:5173",
        )
        database_path = (
            Path(configured_database_path)
            if configured_database_path
            else project_root / "data" / "negotiation_ai.sqlite3"
        )
        if not database_path.is_absolute():
            database_path = project_root / database_path
        return cls(
            project_root=project_root,
            data_dir=project_root / "data",
            database_path=database_path.resolve(),
            simulator_response_delay_ms=(int(configured("SIMULATOR_RESPONSE_DELAY_MS")) if configured("SIMULATOR_RESPONSE_DELAY_MS") is not None else None),
            max_negotiation_rounds=int(configured("MAX_NEGOTIATION_ROUNDS", "5")),
            anthropic_api_key=configured("ANTHROPIC_API_KEY"),
            anthropic_model=configured("ANTHROPIC_MODEL", "claude-haiku-4-5-20251001")
            or "claude-haiku-4-5-20251001",
            anthropic_strategy_model=configured(
                "ANTHROPIC_STRATEGY_MODEL", "claude-haiku-4-5-20251001"
            )
            or "claude-haiku-4-5-20251001",
            anthropic_max_tokens=int(
                configured("ANTHROPIC_MAX_TOKENS", "4096") or "4096"
            ),
            mock_listings_path=(
                Path(configured_listings_path)
                if configured_listings_path
                else project_root / "backend" / "data" / "listings.json"
            ),
            cors_allowed_origins=[
                origin.strip()
                for origin in (configured_origins or "").split(",")
                if origin.strip()
            ],
        )


settings = Settings.from_env()
