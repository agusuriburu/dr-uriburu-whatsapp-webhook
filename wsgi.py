import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from bot import application  # noqa: E402,F401  (WSGI entry point)
