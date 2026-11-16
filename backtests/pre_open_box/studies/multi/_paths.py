"""Lets the scripts in studies/multi/ import the project packages (run them from anywhere)."""
import os
import sys

PROJECT_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))   # pre_open_box/
if PROJECT_DIR not in sys.path:
    sys.path.insert(0, PROJECT_DIR)
