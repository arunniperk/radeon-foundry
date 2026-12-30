"""Check generated Python syntax without executing model output."""
import ast
import re


def python_blocks(text):
    blocks = []
    language = None
    for line in text.splitlines():
        if language is None:
            fence = re.fullmatch(r'```([^`]*)', line.strip())
            if fence:
                language = fence[1].strip().lower()
                lines = []
        elif line.strip() == '```':
            if language in ('python', 'py', 'python3', ''):
                blocks.append('\n'.join(lines))
            language = None
        else:
            lines.append(line)
    if language is not None:
        return []
    return blocks if '```' in text else [text]


def check_python(text):
    try:
        trees = [ast.parse(block.strip()) for block in python_blocks(text)]
    except (SyntaxError, ValueError, RecursionError):
        return False
    return all(tree.body for tree in trees) and any(
        isinstance(node, ast.FunctionDef) for tree in trees for node in ast.walk(tree))
