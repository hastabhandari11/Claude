
import os
from dotenv import load_dotenv
load_dotenv()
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
              
        import requests

        url = f"https://api.elevenlabs.io/v1/text-to-speech/{voice_id}"

        headers = {
            "xi-api-key": api_key,
            "Content-Type": "application/json",
            "Accept": "audio/mpeg"
        }

        data = {
            "text": text,
            "model_id": "eleven_multilingual_v2"
        }

        response = requests.post(
            url,
            headers=headers,
            json=data,
            timeout=120
        )

        if not response.ok:
            return f"ElevenLabs error: {response.status_code} {response.text[:300]}"

        output = OUTPUT / "voice.mp3"
        output.write_bytes(response.content)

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
@mcp.tool()
def create_video_with_narration(
    image_files: list[str],
    narration_text: str,
    output_name: str = "narrated_video.mp4"
) -> str:
    """Create a video with AI voice and synchronized subtitles."""

    if not image_files or not narration_text.strip():
        return "Images and narration text are required."

    if not shutil.which("ffmpeg") or not shutil.which("ffprobe"):
        return "FFmpeg and FFprobe are required."

    api_key = os.getenv("ELEVENLABS_API_KEY")
    voice_id = os.getenv("ELEVENLABS_VOICE_ID")

    if not api_key or not voice_id:
        return "ElevenLabs API key or Voice ID is missing."

    paths = [Path(p).resolve() for p in image_files]

    if any(not p.is_file() for p in paths):
        return "One or more images were not found."

    if any(p.suffix.lower() not in {".jpg", ".jpeg", ".png"} for p in paths):
        return "Only JPG and PNG images are supported."

    output = OUTPUT / Path(output_name).name
    audio_path = OUTPUT / "voice.mp3"
    subtitle_path = OUTPUT / "subtitles.srt"

    try:
        # STEP 1: Generate AI voice
                      # STEP 1: Generate AI voice
        import requests

        url = f"https://api.elevenlabs.io/v1/text-to-speech/{voice_id}"

        headers = {
            "xi-api-key": api_key,
            "Content-Type": "application/json",
            "Accept": "audio/mpeg"
        }

        data = {
            "text": narration_text,
            "model_id": "eleven_multilingual_v2"
        }

        response = requests.post(
            url,
            headers=headers,
            json=data,
            timeout=120
        )

        if not response.ok:
            return f"ElevenLabs error {response.status_code}: {response.text[:500]}"

        audio_path.write_bytes(response.content)

        if not audio_path.is_file() or audio_path.stat().st_size == 0:
            return "Voice generation failed."
        # STEP 2: Get voice duration
        probe = subprocess.run(
            [
                "ffprobe", "-v", "error",
                "-show_entries", "format=duration",
                "-of", "default=noprint_wrappers=1:nokey=1",
                str(audio_path)
            ],
            capture_output=True,
            text=True,
            check=True
        )

        duration = float(probe.stdout.strip())

        if duration <= 0:
            return "Invalid audio duration."

        # STEP 3: Generate synchronized subtitles
        from faster_whisper import WhisperModel

        model = WhisperModel(
            "tiny",
            device="cpu",
            compute_type="int8"
        )

        segments, info = model.transcribe(str(audio_path))

        def timestamp(seconds):
            ms = int(seconds * 1000)
            h, ms = divmod(ms, 3600000)
            m, ms = divmod(ms, 60000)
            s, ms = divmod(ms, 1000)
            return f"{h:02}:{m:02}:{s:02},{ms:03}"

        subtitle_lines = []

        for index, segment in enumerate(segments, 1):
            subtitle_lines.extend([
                str(index),
                f"{timestamp(segment.start)} --> {timestamp(segment.end)}",
                segment.text.strip(),
                ""
            ])

        if not subtitle_lines:
            return "No speech detected for subtitles."

        subtitle_path.write_text(
            "\n".join(subtitle_lines),
            encoding="utf-8"
        )

        # STEP 4: Create slideshow matching voice duration
        image_duration = duration / len(paths)

        command = ["ffmpeg", "-y"]

        for path in paths:
            command.extend([
                "-loop", "1",
                "-t", str(image_duration),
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

        inputs = "".join(f"[v{i}]" for i in range(len(paths)))

        filters.append(
            f"{inputs}concat=n={len(paths)}:v=1:a=0[outv]"
        )

        command.extend([
            "-i", str(audio_path),
            "-i", str(subtitle_path),
            "-filter_complex", ";".join(filters),
            "-map", "[outv]",
            "-map", f"{len(paths)}:a:0",
            "-map", f"{len(paths)+1}:s:0",
            "-c:v", "libx264",
            "-c:a", "aac",
            "-c:s", "mov_text",
            "-shortest",
            str(output)
        ])

        result = subprocess.run(
            command,
            capture_output=True,
            text=True,
            timeout=600
        )

        if result.returncode != 0:
            return f"FFmpeg error: {result.stderr[-2000:]}"

        # STEP 5: Verify final audio stream
        check = subprocess.run(
            [
                "ffprobe", "-v", "error",
                "-select_streams", "a",
                "-show_entries", "stream=codec_name",
                "-of", "csv=p=0",
                str(output)
            ],
            capture_output=True,
            text=True
        )

        if not check.stdout.strip():
            output.unlink(missing_ok=True)
            return "ERROR: Final video has no audio stream."

        return (
            "SUCCESS: Video created with AI narration!\n"
            f"Video: {output}\n"
            f"Voice: {audio_path}\n"
            f"Subtitles: {subtitle_path}\n"
            f"Duration: {duration:.2f} seconds\n"
            f"Audio codec: {check.stdout.strip()}"
        )

    except Exception as e:
        return f"Video generation error: {e}"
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
