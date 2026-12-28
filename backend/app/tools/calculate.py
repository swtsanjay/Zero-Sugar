import ast
import operator


TOOL = {
    "type": "function",
    "function": {
        "name": "calculate",
        "description": "Evaluate arithmetic with numbers, parentheses, +, -, *, /, and % for remainder. Express 18 percent as 0.18.",
        "parameters": {
            "type": "object",
            "properties": {"expression": {"type": "string"}},
            "required": ["expression"],
            "additionalProperties": False,
        },
    },
}


BINARY_OPERATORS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.Mod: operator.mod,
}
UNARY_OPERATORS = {ast.UAdd: operator.pos, ast.USub: operator.neg}


def evaluate_arithmetic(node: ast.AST):
    if isinstance(node, ast.Constant) and type(node.value) in (int, float):
        result = node.value
    elif isinstance(node, ast.BinOp) and type(node.op) in BINARY_OPERATORS:
        result = BINARY_OPERATORS[type(node.op)](
            evaluate_arithmetic(node.left), evaluate_arithmetic(node.right)
        )
    elif isinstance(node, ast.UnaryOp) and type(node.op) in UNARY_OPERATORS:
        result = UNARY_OPERATORS[type(node.op)](evaluate_arithmetic(node.operand))
    else:
        raise ValueError("Use only numbers, parentheses, +, -, *, /, and % (remainder).")

    if not -1e100 <= result <= 1e100:
        raise ValueError("Numbers and intermediate results must be between -1e100 and 1e100.")
    return result


def calculate(expression: str) -> dict:
    if not isinstance(expression, str) or not 0 < len(expression.strip()) <= 256:
        raise ValueError("Provide an arithmetic expression of up to 256 characters.")
    try:
        parsed = ast.parse(expression.strip(), mode="eval")
    except SyntaxError as error:
        raise ValueError("Invalid arithmetic expression.") from error
    try:
        return {"result": evaluate_arithmetic(parsed.body)}
    except ZeroDivisionError as error:
        raise ValueError("Division or remainder by zero is undefined.") from error
