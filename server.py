
import os
import shutil
import subprocess
import uvicorn

from mcp.server.mcpserver import MCPServer
from mcp.server.transport_security import TransportSecuritySettings

mcp = MCPServer("Claude AI Video Studio")


@mcp.tool()
def hello(name: str = "User") -> str:
    """Test MCP connection."""
    return f"Hello {name}! MCP Server is working."


@mcp.tool()
def ffmpeg_status() -> str:
    """Check FFmpeg installation."""
    if not shutil.which("ffmpeg"):
        return "FFmpeg is not installed."

    result = subprocess.run(
        ["ffmpeg", "-version"],
        capture_output=True,
        text=True,
        timeout=10
    )
    return result.stdout.splitlines()[0]


@mcp.tool()
def studio_info() -> str:
    """Show AI Video Studio status."""
    return (
        "Claude AI Video Studio is online.\n"
        "FFmpeg: Installed\n"
        "Whisper: Pending setup\n"
        "ElevenLabs: Pending API setup\n"
        "Video tools: Pending setup"
    )


hostname = os.environ.get(
    "RENDER_EXTERNAL_HOSTNAME",
    "claude-mcp-server-xam8.onrender.com"
)

security = TransportSecuritySettings(
    allowed_hosts=[hostname, f"{hostname}:*"],
    allowed_origins=[
        "https://claude.ai",
        "https://www.claude.ai"
    ]
)

app = mcp.streamable_http_app(
    stateless_http=True,
    transport_security=security
)

if __name__ == "__main__":
    uvicorn.run(
        app,
        host="0.0.0.0",
        port=int(os.environ.get("PORT", 10000))
    )
    
