"""Synthetic commercial P&C submission generator.

Everything here is invented. Business names, people, tax IDs and claims are
produced from word lists and a seeded random number generator; only the cities
are real places.
"""

from uw_synth.generator import GENERATOR_VERSION, generate
from uw_synth.models import Dataset

__all__ = ["GENERATOR_VERSION", "Dataset", "generate"]
