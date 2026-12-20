
import os
import shutil
import subprocess

import uvicorn
from mcp.server.fastmcp import FastMCP
from mcp.server.transport_security import TransportSecuritySettings

mcp = FastMCP(
    "Claude AI Video Studio",
    stateless_http=True
)


@mcp.tool()
def hello(name: str = "User") -> str:
    """Claude MCP connection test."""
    return f"Hello {name}! MCP Server is working."


@mcp.tool()
def ffmpeg_status() -> str:
    """Check whether FFmpeg is installed."""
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
    """Show available AI Video Studio services."""
    return (
        "Claude AI Video Studio\n"
        "FFmpeg: Installed in Docker image\n"
        "Whisper: API setup pending\n"
        "ElevenLabs: API setup pending\n"
        "Video tools: Setup pending"
    )


@mcp.custom_route("/health", methods=["GET"])
async def health(request):
    from starlette.responses import JSONResponse
    return JSONResponse({"status": "online"})


hostname = os.environ.get("RENDER_EXTERNAL_HOSTNAME")

if hostname:
    security = TransportSecuritySettings(
        allowed_hosts=[hostname, f"{hostname}:*"]
    )
else:
    security = TransportSecuritySettings(
        allowed_hosts=["localhost", "127.0.0.1"]
    )

app = mcp.streamable_http_app(
    transport_security=security
)

if __name__ == "__main__":
    uvicorn.run(
        app,
        host="0.0.0.0",
        port=int(os.environ.get("PORT", 10000))
    )
  
