from enum import Enum


class FridgeUsage(str, Enum):
    PRIVATE = "PRIVATE"
    SHARED = "SHARED"
    NONE = "NONE"
