"""Contract Guard — a contract-clause citation verification agent.

Every warning the agent emits must survive three checks:
  1. its quote is an exact, contiguous substring of the cited clause,
  2. the statute it cites is one of the curated statute references, and
  3. a Future AGI `ai-evaluation` faithfulness judge scores the explanation
     against the quoted clause + statute text as fully supported.
"""

__version__ = "1.0.0"
