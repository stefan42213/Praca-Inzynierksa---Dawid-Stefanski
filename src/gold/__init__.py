"""Kod czesci projektowej pracy inzynierskiej: handel automatyczny na rynku zlota."""

import os
from pathlib import Path

os.environ.setdefault("MPLCONFIGDIR", str(Path(__file__).resolve().parents[2] / ".cache" / "matplotlib"))
