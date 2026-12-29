import json
from typing import Callable, NamedTuple, Optional
from uuid import UUID

from app.tools.get_current_time import TOOL as GET_CURRENT_TIME_TOOL, get_current_time
from app.tools.calculate import TOOL as CALCULATE_TOOL, calculate
from app.tools.search_conversations import TOOL as SEARCH_CONVERSATIONS_TOOL, search_conversations
from app.tools.get_conversation_messages import TOOL as GET_CONVERSATION_MESSAGES_TOOL, get_conversation_messages
from app.tools.search_web import TOOL as SEARCH_WEB_TOOL, search_web
from app.tools.read_pdf_pages import TOOL as READ_PDF_PAGES_TOOL, read_pdf_pages
from app.tools.read_file import TOOL as READ_FILE_TOOL, read_file
from app.tools.list_files import TOOL as LIST_FILES_TOOL, list_files
from app.tools.run_command import TOOL as RUN_COMMAND_TOOL, run_command
from app.tools.search_emails import TOOL as SEARCH_EMAILS_TOOL, search_emails
from app.tools.read_email_thread import TOOL as READ_EMAIL_THREAD_TOOL, read_email_thread

TOOLS = [
    GET_CURRENT_TIME_TOOL,
    CALCULATE_TOOL,
    SEARCH_CONVERSATIONS_TOOL,
    GET_CONVERSATION_MESSAGES_TOOL,
    SEARCH_WEB_TOOL,
    READ_PDF_PAGES_TOOL,
    LIST_FILES_TOOL,
    READ_FILE_TOOL,
    RUN_COMMAND_TOOL,
    SEARCH_EMAILS_TOOL,
    READ_EMAIL_THREAD_TOOL,
]


class ToolHandler(NamedTuple):
    function: Callable[..., dict]
    context_fields: tuple[str, ...] = ()


TOOL_HANDLERS = {
    "get_current_time": ToolHandler(get_current_time),
    "calculate": ToolHandler(calculate),
    "search_web": ToolHandler(search_web),
    "search_conversations": ToolHandler(search_conversations, ("user_id", "conversation_id")),
    "get_conversation_messages": ToolHandler(get_conversation_messages, ("user_id",)),
    "read_pdf_pages": ToolHandler(read_pdf_pages, ("user_id", "conversation_id")),
    "read_file": ToolHandler(read_file, ("user_id",)),
    "list_files": ToolHandler(list_files, ("user_id",)),
    "run_command": ToolHandler(run_command, ("user_id",)),
    "search_emails": ToolHandler(search_emails, ("user_id",)),
    "read_email_thread": ToolHandler(read_email_thread, ("user_id",)),
}


def run_tool(
    name: str,
    arguments: object,
    *,
    user_id: Optional[UUID] = None,
    conversation_id: Optional[UUID] = None,
) -> str:
    handler = TOOL_HANDLERS.get(name)
    if handler is None:
        return json.dumps({"error": "Unknown tool."})
    if "user_id" in handler.context_fields and user_id is None:
        return json.dumps({"error": "Conversation tools require a signed-in user."})
    if not isinstance(arguments, dict):
        return json.dumps({"error": "Tool arguments must be a JSON object."})
    if arguments.keys() & set(handler.context_fields):
        return json.dumps({"error": "Arguments do not match the tool schema."})

    context = {"user_id": user_id, "conversation_id": conversation_id}
    trusted_arguments = {field: context[field] for field in handler.context_fields}
    try:
        result = handler.function(**arguments, **trusted_arguments)
    except TypeError:
        result = {"error": "Arguments do not match the tool schema."}
    except ValueError as error:
        result = {"error": str(error)}
    return json.dumps(result)
