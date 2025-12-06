from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
import subprocess
import os
import sys
import uuid
import requests
import shutil
from typing import Optional


# Video configuration
WIDTH = 1080
HEIGHT = 1920
FPS = 30
GREY_DURATION = 3.5
COLOR_DURATION = 5.0
TRANSITION_DURATION = 0.8

# Directories
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
TEMP_DIR = os.path.join(BASE_DIR, "temp")
OUTPUT_DIR = os.path.join(BASE_DIR, "videos")
MUSIC_DIR = os.path.join(BASE_DIR, "music")
FONT_DIR = os.path.join(BASE_DIR, "font")

# Create directories if they don't exist
os.makedirs(TEMP_DIR, exist_ok=True)
os.makedirs(OUTPUT_DIR, exist_ok=True)

# FastAPI app
app = FastAPI(
    title="Video Generation API",
    description="Generate grey-to-color reveal videos with text overlays",
    version="1.0.0"
)


class VideoRequest(BaseModel):
    image_url: str
    video_type: int = 1


class VideoResponse(BaseModel):
    success: bool
    video_url: Optional[str] = None
    error: Optional[str] = None


def calculate_total_duration() -> float:
    return GREY_DURATION + COLOR_DURATION - TRANSITION_DURATION


def download_image(url: str, output_path: str) -> bool:
    """Download image from URL"""
    try:
        response = requests.get(url, timeout=30)
        response.raise_for_status()
        with open(output_path, 'wb') as f:
            f.write(response.content)
        return True
    except Exception as e:
        print(f"Error downloading image: {e}")
        return False


def generate_video(image_path: str, output_path: str, audio_path: Optional[str] = None, audio_volume: float = 0.3):
    """Generate grey-to-color reveal video"""
    total_duration = calculate_total_duration()
    grey_frames = int(GREY_DURATION * FPS)
    color_frames = int(COLOR_DURATION * FPS)
    transition_offset = GREY_DURATION - TRANSITION_DURATION
    
    # Font path
    font_path = os.path.join(FONT_DIR, "roboto_bold.ttf").replace("\\", "/")
    font_path = font_path.replace(":", "\\:")
    
    # Resolution for zoompan
    ZP_WIDTH = WIDTH * 2
    ZP_HEIGHT = HEIGHT * 2
    
    # Text timing
    text1_start = 0.3
    text1_end = GREY_DURATION
    text2_start = GREY_DURATION
    text2_end = total_duration - 0.3
    
    # Build filter
    filter_complex = (
        f"[0:v]scale={ZP_WIDTH}:{ZP_HEIGHT}:force_original_aspect_ratio=increase,"
        f"crop={ZP_WIDTH}:{ZP_HEIGHT}:(iw-{ZP_WIDTH})/2:(ih-{ZP_HEIGHT})/2,"
        f"zoompan=z='1.0+0.25*on/{grey_frames}':"
        f"d={grey_frames}:fps={FPS}:"
        f"x='(iw-iw/zoom)/2':y='(ih-ih/zoom)/2':"
        f"s={ZP_WIDTH}x{ZP_HEIGHT},"
        f"scale={WIDTH}:{HEIGHT},"
        f"setpts=PTS-STARTPTS,"
        f"hue=s=0,eq=brightness=-0.02:contrast=1.08,"
        f"format=yuv420p[grey];"
        
        f"[1:v]scale={ZP_WIDTH}:{ZP_HEIGHT}:force_original_aspect_ratio=increase,"
        f"crop={ZP_WIDTH}:{ZP_HEIGHT}:(iw-{ZP_WIDTH})/2:(ih-{ZP_HEIGHT})/2,"
        f"zoompan=z='1.25-0.25*on/{color_frames}':"
        f"d={color_frames}:fps={FPS}:"
        f"x='(iw-iw/zoom)/2':y='(ih-ih/zoom)/2':"
        f"s={ZP_WIDTH}x{ZP_HEIGHT},"
        f"scale={WIDTH}:{HEIGHT},"
        f"setpts=PTS-STARTPTS,"
        f"eq=saturation=1.15:contrast=1.02,"
        f"format=yuv420p[color];"
        
        f"[grey][color]xfade=transition=fade:duration={TRANSITION_DURATION}:"
        f"offset={transition_offset}[xfaded];"
        
        f"[xfaded]drawtext="
        f"text='New prompt added...':"
        f"fontfile='{font_path}':"
        f"fontsize=64:"
        f"fontcolor=white:"
        f"x=(w-text_w)/2:"
        f"y=h-150:"
        f"box=1:"
        f"boxcolor=black@0.65:"
        f"boxborderw=25:"
        f"enable='between(t,{text1_start},{text1_end})':"
        f"alpha='if(lt(t,{text1_start+0.5}),(t-{text1_start})/0.5,if(gt(t,{text1_end-0.5}),({text1_end}-t)/0.5,1))'[text1];"
        
        f"[text1]drawtext="
        f"text='Grab it from the bio!':"
        f"fontfile='{font_path}':"
        f"fontsize=64:"
        f"fontcolor=white:"
        f"x=(w-text_w)/2:"
        f"y=h-150:"
        f"box=1:"
        f"boxcolor=black@0.65:"
        f"boxborderw=25:"
        f"enable='between(t,{text2_start},{text2_end})':"
        f"alpha='if(lt(t,{text2_start+0.5}),(t-{text2_start})/0.5,if(gt(t,{text2_end-0.5}),({text2_end}-t)/0.5,1))'[vout]"
    )
    
    # Build command
    cmd = ['ffmpeg', '-y']
    cmd.extend(['-loop', '1', '-t', str(GREY_DURATION + 1), '-i', image_path])
    cmd.extend(['-loop', '1', '-t', str(COLOR_DURATION + 1), '-i', image_path])
    
    if audio_path and os.path.isfile(audio_path):
        cmd.extend(['-i', audio_path])
        fade_dur = min(1.0, total_duration / 5)
        audio_filter = (
            f";[2:a]aloop=loop=-1:size=2e+09,"
            f"afade=t=in:st=0:d={fade_dur},"
            f"afade=t=out:st={total_duration - fade_dur}:d={fade_dur},"
            f"volume={audio_volume},atrim=0:{total_duration}[aout]"
        )
        cmd.extend(['-filter_complex', filter_complex + audio_filter])
        cmd.extend(['-map', '[vout]', '-map', '[aout]'])
    else:
        cmd.extend(['-filter_complex', filter_complex])
        cmd.extend(['-map', '[vout]'])
    
    cmd.extend([
        '-c:v', 'libx264',
        '-preset', 'medium',
        '-crf', '23',
        '-pix_fmt', 'yuv420p',
        '-movflags', '+faststart',
        '-t', str(total_duration),
    ])
    
    if audio_path and os.path.isfile(audio_path):
        cmd.extend(['-c:a', 'aac', '-b:a', '192k'])
    
    cmd.append(output_path)
    
    # Execute
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        raise Exception(f"FFmpeg error: {result.stderr}")
    
    return True


@app.get("/")
async def root():
    """Health check endpoint"""
    return {"status": "ok", "message": "Video Generation API is running"}


@app.post("/generate", response_model=VideoResponse)
async def generate(request: VideoRequest):
    """
    Generate a grey-to-color reveal video
    
    - **image_url**: URL of the image to use
    - **video_type**: Music type (1, 2, etc.) - matches music_1.mp3, music_2.mp3, etc.
    """
    try:
        # Generate unique ID
        video_id = str(uuid.uuid4())[:8]
        
        # Paths
        image_path = os.path.join(TEMP_DIR, f"{video_id}.png")
        output_path = os.path.join(OUTPUT_DIR, f"{video_id}.mp4")
        audio_path = os.path.join(MUSIC_DIR, f"music_{request.video_type}.mp3")
        
        # Download image
        if not download_image(request.image_url, image_path):
            raise HTTPException(status_code=400, detail="Failed to download image")
        
        # Check if audio exists
        if not os.path.isfile(audio_path):
            audio_path = None
        
        # Generate video
        generate_video(image_path, output_path, audio_path)
        
        # Clean up temp image
        if os.path.exists(image_path):
            os.remove(image_path)
        
        # Return video URL
        return VideoResponse(
            success=True,
            video_url=f"/videos/{video_id}.mp4"
        )
        
    except Exception as e:
        return VideoResponse(
            success=False,
            error=str(e)
        )


@app.get("/videos/{filename}")
async def get_video(filename: str):
    """Serve generated videos"""
    video_path = os.path.join(OUTPUT_DIR, filename)
    if not os.path.exists(video_path):
        raise HTTPException(status_code=404, detail="Video not found")
    return FileResponse(video_path, media_type="video/mp4")


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
