"""Person 2's package. Importing contracts never downloads model weights."""
from .config import EngineConfig
from .schemas import Category, DocumentInput, SchemaError
from .intelligence_engine import FinancialIntelligenceEngine

__all__ = ["EngineConfig", "Category", "DocumentInput", "SchemaError", "FinancialIntelligenceEngine"]
__version__ = "0.1.0"

