
import os
import shutil
import subprocess

import uvicorn
from mcp.server.fastmcp import FastMCP

mcp = FastMCP("Claude AI Video Studio")


@mcp.tool()
def hello(name: str = "User") -> str:
    """Test Claude MCP connection."""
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


@mcp.custom_route("/health", methods=["GET"])
async def health(request):
    from starlette.responses import JSONResponse
    return JSONResponse({"status": "online"})


app = mcp.streamable_http_app()


if __name__ == "__main__":
    uvicorn.run(
        app,
        host="0.0.0.0",
        port=int(os.environ.get("PORT", 10000))
    )
    
