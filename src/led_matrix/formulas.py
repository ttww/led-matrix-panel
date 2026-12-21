"""Bounded arithmetic on a single numeric reading, without code execution."""

import ast
import math
import operator
from functools import lru_cache

OPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
       ast.Div: operator.truediv, ast.Mod: operator.mod}


@lru_cache(maxsize=256)
def parse_formula(text):
    if not isinstance(text, str) or not text.strip() or len(text) > 120:
        raise ValueError("Enter a formula using value")
    try:
        tree = ast.parse(text.strip(), mode="eval").body
    except SyntaxError as exc:
        raise ValueError("Invalid arithmetic formula") from exc

    def check(node):
        if isinstance(node, ast.Name) and node.id == "value":
            return
        if isinstance(node, ast.Constant) and type(node.value) in (int, float) and math.isfinite(node.value):
            return
        if isinstance(node, ast.BinOp) and type(node.op) in OPS:
            check(node.left)
            check(node.right)
            return
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.USub, ast.UAdd)):
            check(node.operand)
            return
        raise ValueError("Use value, numbers, parentheses and + - * / %")
    check(tree)
    return tree


def calculate(text, value):
    def visit(node):
        if isinstance(node, ast.Name):
            return float(value)
        if isinstance(node, ast.Constant):
            return float(node.value)
        if isinstance(node, ast.UnaryOp):
            return visit(node.operand) * (-1 if isinstance(node.op, ast.USub) else 1)
        return OPS[type(node.op)](visit(node.left), visit(node.right))

    try:
        result = visit(parse_formula(text))
        return result if math.isfinite(result) else None
    except (ArithmeticError, ValueError, TypeError):
        return None
