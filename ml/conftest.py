"""Ensure the ml/ directory is importable so `data_generation` resolves in tests."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
