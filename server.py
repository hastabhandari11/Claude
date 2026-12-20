
import os
import shutil
import subprocess
from pathlib import Path

import uvicorn
from mcp.server.fastmcp import FastMCP
from mcp.server.transport_security import TransportSecuritySettings


# Allow the actual Render hostname
security = TransportSecuritySettings(
    enable_dns_rebinding_protection=True,
    allowed_hosts=[
        "claude-mcp-server-xam8.onrender.com",
        "claude-mcp-server-xam8.onrender.com:*"
    ]
)

mcp = FastMCP(
    "Claude AI Video Studio",
    transport_security=security
)

OUTPUT = Path("/tmp/ai_video_studio")
OUTPUT.mkdir(exist_ok=True)


def whisper_status():
    try:
        import faster_whisper
        return True
    except ImportError:
        return False


@mcp.tool()
def studio_info() -> str:
    """Check all studio components."""
    return (
        "AI VIDEO STUDIO\n"
        f"FFmpeg: {'Ready' if shutil.which('ffmpeg') else 'Missing'}\n"
        f"FFprobe: {'Ready' if shutil.which('ffprobe') else 'Missing'}\n"
        f"yt-dlp: {'Ready' if shutil.which('yt-dlp') else 'Missing'}\n"
        f"Whisper: {'Ready' if whisper_status() else 'Not loaded'}\n"
        f"ElevenLabs: {'API configured' if os.getenv('ELEVENLABS_API_KEY') else 'API pending'}"
    )


@mcp.tool()
def ffmpeg_status() -> str:
    """Check FFmpeg version."""
    if not shutil.which("ffmpeg"):
        return "FFmpeg not installed."

    result = subprocess.run(
        ["ffmpeg", "-version"],
        capture_output=True,
        text=True,
        timeout=10
    )
    return result.stdout.splitlines()[0]


@mcp.tool()
def transcribe_audio(file_path: str) -> str:
    """Transcribe an audio file using Whisper."""
    path = Path(file_path).resolve()

    if not path.is_file():
        return "Audio file not found."

    try:
        from faster_whisper import WhisperModel

        model = WhisperModel(
            "tiny",
            device="cpu",
            compute_type="int8"
        )

        segments, info = model.transcribe(str(path))

        lines = [
            f"[{s.start:.2f} - {s.end:.2f}] {s.text}"
            for s in segments
        ]

        return "\n".join(lines) or "No speech detected."

    except Exception as e:
        return f"Whisper error: {e}"


@mcp.tool()
def generate_voice(text: str) -> str:
    """Generate an MP3 voice using ElevenLabs."""
    api_key = os.getenv("ELEVENLABS_API_KEY")
    voice_id = os.getenv("ELEVENLABS_VOICE_ID")

    if not api_key or not voice_id:
        return "Configure ElevenLabs environment variables in Render."

    try:
        from elevenlabs.client import ElevenLabs

        client = ElevenLabs(api_key=api_key)

        audio = client.text_to_speech.convert(
            text=text,
            voice_id=voice_id,
            model_id="eleven_multilingual_v2"
        )

        output = OUTPUT / "voice.mp3"

        with open(output, "wb") as f:
            for chunk in audio:
                f.write(chunk)

        return f"Voice generated: {output}"

    except Exception as e:
        return f"ElevenLabs error: {e}"


@mcp.tool()
def video_info(file_path: str) -> str:
    """Read video metadata."""
    path = Path(file_path).resolve()

    if not path.is_file():
        return "Video file not found."

    result = subprocess.run(
        [
            "ffprobe", "-v", "error",
            "-show_entries", "format=duration,format_name",
            "-of", "default=noprint_wrappers=1",
            str(path)
        ],
        capture_output=True,
        text=True,
        timeout=20
    )

    return result.stdout or result.stderr


@mcp.tool()
def create_video_from_images(
    image_files: list[str],
    output_name: str = "final_video.mp4"
) -> str:
    """Create a basic slideshow video from images."""
    if not image_files:
        return "No images provided."

    paths = [Path(p).resolve() for p in image_files]

    if any(not p.is_file() for p in paths):
        return "One or more image files were not found."

    if any(
        p.suffix.lower() not in {".jpg", ".jpeg", ".png"}
        for p in paths
    ):
        return "Only JPG and PNG images are supported."

    output = OUTPUT / Path(output_name).name

    command = ["ffmpeg", "-y"]

    for path in paths:
        command.extend([
            "-loop", "1",
            "-t", "3",
            "-i", str(path)
        ])

    filters = []

    for i in range(len(paths)):
        filters.append(
            f"[{i}:v]scale=1280:720:"
            f"force_original_aspect_ratio=decrease,"
            f"pad=1280:720:(ow-iw)/2:(oh-ih)/2,"
            f"setsar=1,fps=25,format=yuv420p[v{i}]"
        )

    inputs = "".join(
        f"[v{i}]" for i in range(len(paths))
    )

    filters.append(
        f"{inputs}concat=n={len(paths)}:v=1:a=0[outv]"
    )

    command.extend([
        "-filter_complex", ";".join(filters),
        "-map", "[outv]",
        "-c:v", "libx264",
        str(output)
    ])

    try:
        result = subprocess.run(
            command,
            capture_output=True,
            text=True,
            timeout=180
        )

        if result.returncode != 0:
            return f"FFmpeg error: {result.stderr[-1500:]}"

        return f"Video created: {output}"

    except Exception as e:
        return f"Video creation error: {e}"


@mcp.custom_route("/health", methods=["GET"])
async def health(request):
    from starlette.responses import JSONResponse
    return JSONResponse({"status": "online"})


app = mcp.streamable_http_app()


if __name__ == "__main__":
    uvicorn.run(
        app,
        host="0.0.0.0",
        port=int(os.getenv("PORT", "10000"))
    )
