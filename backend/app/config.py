import os
from pathlib import Path
from pydantic import BaseModel


class Settings(BaseModel):
    project_root: Path = Path(__file__).resolve().parents[2]
    data_dir: Path = project_root / "data"
    default_csv: str = "approved_listings.csv"
    demo_replies: str = "demo_replies.json"
    messaging_mode: str = "simulator"
    whatsapp_access_token: str | None = None
    whatsapp_phone_number_id: str | None = None
    whatsapp_graph_api_version: str | None = None
    whatsapp_verify_token: str | None = None
    whatsapp_app_secret: str | None = None
    gemini_api_key: str | None = None
    gemini_model: str = "gemini-3.5-flash-lite"
    mock_listings_path: Path = project_root / "backend" / "data" / "listings.json"

    @classmethod
    def from_env(cls) -> "Settings":
        project_root = Path(__file__).resolve().parents[2]
        configured_listings_path = os.getenv("LISTINGS_PATH")
        return cls(
            project_root=project_root,
            data_dir=project_root / "data",
            messaging_mode=os.getenv("MESSAGING_MODE", "simulator"),
            whatsapp_access_token=os.getenv("WHATSAPP_ACCESS_TOKEN"),
            whatsapp_phone_number_id=os.getenv("WHATSAPP_PHONE_NUMBER_ID"),
            whatsapp_graph_api_version=os.getenv("WHATSAPP_GRAPH_API_VERSION"),
            whatsapp_verify_token=os.getenv("WHATSAPP_VERIFY_TOKEN"),
            whatsapp_app_secret=os.getenv("WHATSAPP_APP_SECRET"),
            gemini_api_key=os.getenv("GEMINI_API_KEY"),
            gemini_model=os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite"),
            mock_listings_path=(
                Path(configured_listings_path)
                if configured_listings_path
                else project_root / "backend" / "data" / "listings.json"
            ),
        )


settings = Settings.from_env()
