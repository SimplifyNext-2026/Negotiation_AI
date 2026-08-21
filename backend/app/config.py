from pathlib import Path
from pydantic import BaseModel


class Settings(BaseModel):
    project_root: Path = Path(__file__).resolve().parents[2]
    data_dir: Path = project_root / "data"
    default_csv: str = "approved_listings.csv"
    demo_replies: str = "demo_replies.json"
    messaging_mode: str = "simulator"


settings = Settings()
