from abc import ABC, abstractmethod
from pathlib import Path


class PropertySourceAdapter(ABC):
    @abstractmethod
    def import_listings(self, path: Path, permission_reference: str) -> dict:
        raise NotImplementedError
