import ast
import json
import operator
from datetime import datetime
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
from functools import partial
from typing import Optional
from uuid import UUID

from app.repository.conversation import search


def search_conversations(
    query: str,
    limit: int = 5,
    *,
    user_id: UUID,
    conversation_id: Optional[UUID],
) -> dict:
    if not isinstance(query, str) or not 0 < len(query.strip()) <= 100:
        raise ValueError("Provide a search phrase between 1 and 100 characters.")
    if type(limit) is not int or not 1 <= limit <= 10:
        raise ValueError("Limit must be an integer from 1 to 10.")

    matches = search(user_id, query.strip(), limit, exclude_conversation_id=conversation_id)
    return {"conversations": [
        {
            "title": match["title"],
            "url": f'/chat/{match["id"]}',
            "updated_at": match["updated_at"].isoformat(),
        }
        for match in matches
    ]}


def get_current_time(timezone: str = "UTC") -> dict:
    if not isinstance(timezone, str) or not 0 < len(timezone) <= 100:
        raise ValueError("Provide an IANA time zone such as Asia/Kolkata.")
    try:
        zone = ZoneInfo(timezone)
    except (ZoneInfoNotFoundError, ValueError) as error:
        raise ValueError("Unknown time zone. Use an IANA name such as Asia/Kolkata.") from error
    return {"timezone": timezone, "datetime": datetime.now(zone).isoformat(timespec="seconds")}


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


TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "get_current_time",
            "description": "Get the current date and time in an IANA time zone. Use UTC if no time zone is requested.",
            "parameters": {
                "type": "object",
                "properties": {"timezone": {"type": "string", "description": "IANA name, e.g. Asia/Kolkata", "default": "UTC"}},
                "additionalProperties": False,
            },
        },
    },
    {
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
    },
    {
        "type": "function",
        "function": {
            "name": "search_conversations",
            "description": (
                "Find the signed-in user's past conversations by a short literal keyword or phrase "
                "in their title or messages. Returns titles, dates, and links. "
                "Use the returned URLs when linking to matches."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string", "minLength": 1, "maxLength": 100},
                    "limit": {"type": "integer", "minimum": 1, "maximum": 10, "default": 5},
                },
                "required": ["query"],
                "additionalProperties": False,
            },
        },
    },
]

TOOL_HANDLERS = {"get_current_time": get_current_time, "calculate": calculate}


def run_tool(
    name: str,
    arguments: object,
    *,
    user_id: Optional[UUID] = None,
    conversation_id: Optional[UUID] = None,
) -> str:
    if name == "search_conversations":
        if user_id is None:
            return json.dumps({"error": "Conversation search requires a signed-in user."})
        if isinstance(arguments, dict) and arguments.keys() - {"query", "limit"}:
            return json.dumps({"error": "Arguments do not match the tool schema."})
        handler = partial(search_conversations, user_id=user_id, conversation_id=conversation_id)
    else:
        handler = TOOL_HANDLERS.get(name)
    if handler is None:
        result = {"error": "Unknown tool."}
    elif not isinstance(arguments, dict):
        result = {"error": "Tool arguments must be a JSON object."}
    else:
        try:
            result = handler(**arguments)
        except TypeError:
            result = {"error": "Arguments do not match the tool schema."}
        except ValueError as error:
            result = {"error": str(error)}
    return json.dumps(result)
