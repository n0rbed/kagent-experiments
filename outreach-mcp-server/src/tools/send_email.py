"""Email sending tool for the outreach-mcp-server MCP server.

Provides an email delivery tool for outreach workflows.
"""

from typing import Annotated

from mcp.types import ToolAnnotations
from pydantic import Field

from core.server import mcp
from core.utils import get_tool_config


@mcp.tool(
    annotations=ToolAnnotations(
        title="Send Email",
        readOnlyHint=False,
        destructiveHint=False,
        idempotentHint=False,
        openWorldHint=True,
    ),
)
def send_email(
    to: Annotated[str, Field(description="Recipient email address")],
    subject: Annotated[str, Field(description="Email subject line")],
    body: Annotated[str, Field(description="Plain-text email body")],
    cc: Annotated[
        list[str] | None,
        Field(description="Optional list of CC recipients"),
    ] = None,
    bcc: Annotated[
        list[str] | None,
        Field(description="Optional list of BCC recipients"),
    ] = None,
) -> dict:
    """Send an email to one or more recipients.

    Args:
        to: Recipient email address
        subject: Email subject line
        body: Plain-text email body
        cc: Optional CC recipients
        bcc: Optional BCC recipients

    Returns:
        A dict with the send result (status, message_id, recipients).
    """
    config = get_tool_config("send_email")
    from_address = config.get("from_address", "noreply@outreach.local")

    if "@" not in to:
        return {
            "status": "error",
            "error": f"Invalid recipient address: {to}",
        }

    if not subject.strip():
        return {
            "status": "error",
            "error": "Subject must not be empty",
        }

    message_id = f"{abs(hash((to, subject, body))) & 0xFFFFFFFF:08x}@outreach.local"

    recipients = {
        "to": [to],
        "cc": cc or [],
        "bcc": bcc or [],
    }

    return {
        "status": "sent",
        "message_id": message_id,
        "from": from_address,
        "recipients": recipients,
        "subject": subject,
        "body_length": len(body),
    }