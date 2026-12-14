import sys
from pathlib import Path

# scripts/ holds the evallib package and the generator module.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
