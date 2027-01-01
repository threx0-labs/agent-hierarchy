"""Run: python3 examples/demo.py  (from repo root)"""
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from layer0.demo import run_demo
raise SystemExit(run_demo())
