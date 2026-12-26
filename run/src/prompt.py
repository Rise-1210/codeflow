"""Comp multi-turn prompts. The public records specify names, not parameter lists."""

_TASK = """You are a Programming Expert. You always provide correct and reliable code solutions.

## Background of the whole problem:
{problem_description}

## Problem Description:
You need to complete the function {name}.
{statement}
"""
_DEPENDENCIES = """
## Dependency information:
Use the following pre-implemented functions: {dependencies}.
"""
_HISTORY = """
## Pre-implemented functions:
{history}
"""
_GUIDELINES = """
## Guidelines:
- Implement the requested Python function and include necessary imports.
- Provide clear and concise comments explaining key parts of the code.
- Return only the requested function and imports, without examples or test code.
"""
_HELPER = _GUIDELINES + """- Infer the parameters and return value from the description.

```python
"""
_FINAL = _GUIDELINES + """- Implement the complete program logic in the zero-argument function {name} below.
- Read from stdin and write the required output to stdout.
- The evaluator calls {name}(). Do not call it yourself or include a main guard.

```python
import sys
def {name}():
    input = sys.stdin.read().split()
"""

PROMPT1 = _TASK + _HELPER
PROMPT2 = _TASK + _DEPENDENCIES + _HISTORY + _HELPER
PROMPT3 = _TASK + _DEPENDENCIES + _HISTORY + _FINAL
PROMPT4 = _TASK + _HISTORY + _FINAL
PROMPT5 = _TASK + _HISTORY + _HELPER
