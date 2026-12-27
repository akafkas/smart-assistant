import os
import smtplib
from email.message import EmailMessage

from agents import Agent, function_tool
from dotenv import load_dotenv

from vector_backend.agent.tool_tracking import report_tool_failure, tracked
from vector_backend.libs.logging.logger import logger
from vector_backend.rag.embeddings import get_embedding
from vector_backend.rag.search_service import search_documents

load_dotenv()  # By default, loads from ".env" in current working dir

@function_tool(failure_error_function=report_tool_failure)
def document_search(query: str) -> str:
    """Search the RAG index for passages relevant to *query*."""
    logger.info("search_tool_invoked", tool="document_search", query=query)

    chunks = search_documents(get_embedding(query), top_k=5)
    if not chunks:
        return "No relevant information found."
    return "\n\n".join(c.text for c in chunks if c.text)

# ---------------------------------------------------------------------------
# Email‑sending tool
# ---------------------------------------------------------------------------


SMTP_HOST = os.getenv("SMTP_HOST")
SMTP_PORT = int(os.getenv("SMTP_PORT", "587"))
SMTP_USER = os.getenv("SMTP_USER")
SMTP_PASS = os.getenv("SMTP_PASS")
FROM_ADDR = os.getenv("FROM_ADDR")

@function_tool(failure_error_function=report_tool_failure)
def send_email(recipient: str, subject: str, body: str) -> str:
    """Send an email with the given subject and body to one recipient."""
    if not SMTP_HOST or not FROM_ADDR:
        raise ValueError("Email is not configured. Set SMTP_HOST and FROM_ADDR in .env.")
    logger.info("email_tool_invoked", tool="send_email", recipient=recipient)

    msg = EmailMessage()
    msg["From"] = FROM_ADDR
    msg["To"] = recipient
    msg["Subject"] = subject
    msg.set_content(body)

    with smtplib.SMTP(SMTP_HOST, SMTP_PORT) as smtp:
        if SMTP_USER and SMTP_PASS:
            smtp.starttls()
            smtp.login(SMTP_USER, SMTP_PASS)
        smtp.send_message(msg)

    logger.info("email_sent", tool="send_email")
    return f"Email sent to {recipient} with subject '{subject}'."

assistant = Agent(
    name="Assistant",
    instructions=(
        "You are a helpful assistant. Before answering, call the `document_search` "
        "tool to look for supporting passages. If the tool returns text, "
        "incorporate it in your answer. If it returns nothing, answer to the "
        "best of your own knowledge. Always reply in the same language as the "
        "last user message, never switch languages for any reason."
        "When the user explicitly asks you to send an email, first draft the "
        "body and then call the `send_email` tool."
    ),
    tools=[tracked(document_search), tracked(send_email)],
    model=os.getenv("OPENAI_MODEL_AGENT", "gpt-4o-mini"),
)
