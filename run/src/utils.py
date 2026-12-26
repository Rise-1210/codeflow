"""Comp prompt builders and common helpers shared by both inference backends."""

import ast
import os
import re
from textwrap import dedent, indent

if __package__:
    from .prompt import PROMPT1, PROMPT2, PROMPT3, PROMPT4, PROMPT5
    from .prompt_single import PROMPT, PROMPT_depend, subproblem_description, subproblem_description_depend
else:  # Also support legacy imports with run/src on sys.path.
    from prompt import PROMPT1, PROMPT2, PROMPT3, PROMPT4, PROMPT5
    from prompt_single import PROMPT, PROMPT_depend, subproblem_description, subproblem_description_depend


def get_filenames_without_extension(folder_path):
    # Initialize an empty list to store filenames without extensions
    filenames = []

    # Iterate over all files in the folder
    for filename in os.listdir(folder_path):
        # Check if the current item is a file (exclude directories)
        if os.path.isfile(os.path.join(folder_path, filename)):
            # Remove the file extension
            name_without_extension = os.path.splitext(filename)[0]
            # Add the filename without extension to the list
            filenames.append(name_without_extension)

    return filenames


def replace_spaces_with_commas(text):
    # Use a regular expression to replace spaces with commas
    # Explanation of the regex:
    # (?<!,) means the preceding character is NOT a comma
    # \s matches any whitespace character
    # (?!,) means the following character is NOT a comma
    result = re.sub(r'(?<!,)\s(?!,)', ',', text)
    return result


def get_uuid(dir):    
    files = os.listdir(dir)
    uuids_in_files = set()
    for file_name in files:
        if file_name.endswith(".json"):  # Process only .json files
            try:
                # Remove the .json suffix (last 5 characters)
                file_uuid = file_name[:-5]
                uuids_in_files.add(file_uuid)
            except ValueError:
                # Ignore files where the filename is not a number
                continue
    return uuids_in_files


def get_input(subproblem, turn_number, overall_turns, problem_description_now, history,
              *, templates=(PROMPT1, PROMPT2, PROMPT3, PROMPT4, PROMPT5)):
    """Only include task text, declared dependencies and earlier generated code."""
    first, dependent, last_dependent, last, independent = templates
    dependencies = subproblem.get("dependencies") or []
    if turn_number == overall_turns:
        template = last_dependent if dependencies else last
    elif dependencies:
        template = dependent
    else:
        template = first if turn_number == 1 else independent

    if not history:
        template = template.replace("\n## Pre-implemented functions:\n{history}\n", "")
    return template.format(
        problem_description=problem_description_now,
        name=subproblem["name"],
        statement=subproblem["statement"],
        dependencies=dependencies,
        history="\n\n".join(f'```python\n{code}\n```' for code in history or []),
    )


def get_input_single(subproblem, turn_number, overall_turns, problem_description_now, history,
                     *, templates=(PROMPT, PROMPT_depend)):
    """Accumulate the specifications, then ask for one complete solution."""
    dependencies = subproblem.get("dependencies") or []
    if turn_number == overall_turns:
        template = templates[1] if dependencies else templates[0]
    else:
        template = subproblem_description_depend if dependencies else subproblem_description
    return template.format(
        problem_description=problem_description_now,
        combined_subproblem_description=history,
        name=subproblem["name"],
        statement=subproblem["statement"],
        dependencies=dependencies,
    )


def extract_code(pred):
    """Take the last fenced Python block or the code completing the prompt's fence."""
    # Every prompt already opens a Python fence. Some completions only close
    # that fence, then add commentary. Do not treat that prose as another block.
    if pred.count("```") == 1 and not pred.lstrip().startswith("```"):
        leading, _, suffix = pred.partition("```")
        if not re.match(r"(?:python|py)[ \t]*\r?\n", suffix, re.I):
            return dedent(leading.strip("\r\n")).strip()
    blocks = re.findall(r"```(?:python|py)?[ \t]*\r?\n(.*?)(?:```|\Z)", pred, re.DOTALL | re.I)
    if blocks:
        return dedent(blocks[-1].strip("\r\n")).strip()
    for pattern in (r"`python\s*(.*?)\s*`", r"-{4,}\s*\n(.*?)\n\s*-{4,}"):
        matches = re.findall(pattern, pred, re.DOTALL)
        if matches:
            return matches[-1].strip()
    return dedent(pred.strip("\r\n")).strip()


def ensure_python_code_block(s):
    return f"```python\n{extract_code(s)}\n```"


def ensure_python_code_block_main(s, subproblem):
    """Only Comp's final turn has a supplied stdin function prefix."""
    code = extract_code(s)
    name = subproblem["name"]
    if code and not re.search(rf"(?m)^\s*def\s+{re.escape(name)}\s*\(", code):
        prefix = f"import sys\ndef {name}():\n    input = sys.stdin.read().split()\n"
        code = prefix + indent(code, "    ")
    return f"```python\n{code}\n```"


def clean_code_block(s):
    return extract_code(s)


def has_print(code_str):
    """
    Use AST to check if the code contains a print call or sys.stdout.write / stdout.write call.
    """
    try:
        tree = ast.parse(code_str)
    except Exception:
        return False  # If parsing fails, assume no output calls are present

    for node in ast.walk(tree):
        # Check for print(...)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == 'print':
            return True

        # Check for sys.stdout.write(...) or stdout.write(...)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
            func_val = node.func.value
            if isinstance(func_val, ast.Attribute):
                # Pattern like sys.stdout.write
                if (isinstance(func_val.value, ast.Name)
                        and func_val.value.id == 'sys'
                        and func_val.attr == 'stdout'
                        and node.func.attr == 'write'):
                    return True
            # Pattern like stdout.write
            if isinstance(func_val, ast.Name) and func_val.id == 'stdout' and node.func.attr == 'write':
                return True

    return False
