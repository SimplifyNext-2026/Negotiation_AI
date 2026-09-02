import os
from pathlib import Path

from dotenv import dotenv_values
from pydantic import BaseModel


class Settings(BaseModel):
    project_root: Path = Path(__file__).resolve().parents[2]
    data_dir: Path = project_root / "data"
    database_path: Path = data_dir / "negotiation_ai.sqlite3"
    default_csv: str = "approved_listings.csv"
    demo_replies: str = "demo_replies.json"
    messaging_mode: str = "simulator"
    whatsapp_access_token: str | None = None
    whatsapp_phone_number_id: str | None = None
    whatsapp_graph_api_version: str | None = None
    whatsapp_verify_token: str | None = None
    whatsapp_app_secret: str | None = None
    whatsapp_live_test_mode: bool = False
    whatsapp_live_test_listing_id: str | None = None
    whatsapp_live_test_recipient: str | None = None
    anthropic_api_key: str | None = None
    anthropic_model: str = "claude-sonnet-5"
    anthropic_max_tokens: int = 4096
    mock_listings_path: Path = project_root / "backend" / "data" / "listings.json"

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

        def enabled(name: str) -> bool:
            return (configured(name, "false") or "false").strip().casefold() == "true"

        configured_listings_path = configured("LISTINGS_PATH")
        configured_database_path = configured("DATABASE_PATH")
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
            messaging_mode=configured("MESSAGING_MODE", "simulator") or "simulator",
            whatsapp_access_token=configured("WHATSAPP_ACCESS_TOKEN"),
            whatsapp_phone_number_id=configured("WHATSAPP_PHONE_NUMBER_ID"),
            whatsapp_graph_api_version=configured("WHATSAPP_GRAPH_API_VERSION"),
            whatsapp_verify_token=configured("WHATSAPP_VERIFY_TOKEN"),
            whatsapp_app_secret=configured("WHATSAPP_APP_SECRET"),
            whatsapp_live_test_mode=enabled("WHATSAPP_LIVE_TEST_MODE"),
            whatsapp_live_test_listing_id=configured("WHATSAPP_LIVE_TEST_LISTING_ID"),
            whatsapp_live_test_recipient=configured("WHATSAPP_LIVE_TEST_RECIPIENT"),
            anthropic_api_key=configured("ANTHROPIC_API_KEY"),
            anthropic_model=configured("ANTHROPIC_MODEL", "claude-sonnet-5")
            or "claude-sonnet-5",
            anthropic_max_tokens=int(
                configured("ANTHROPIC_MAX_TOKENS", "4096") or "4096"
            ),
            mock_listings_path=(
                Path(configured_listings_path)
                if configured_listings_path
                else project_root / "backend" / "data" / "listings.json"
            ),
        )


settings = Settings.from_env()
