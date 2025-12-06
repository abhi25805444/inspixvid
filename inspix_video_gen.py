import subprocess
import os
import sys
from typing import Optional


# Video configuration
WIDTH = 1080
HEIGHT = 1920
FPS = 30
GREY_DURATION = 3.5  # seconds for grey image with zoom-in
COLOR_DURATION = 5.0  # seconds for color reveal with zoom-out
TRANSITION_DURATION = 0.8  # seconds for smooth fade transition


def validate_inputs(image_path: str):
    """Validate image path and FFmpeg availability"""
    if not os.path.isfile(image_path):
        raise FileNotFoundError(f"Image not found: {image_path}")
    
    try:
        subprocess.run(['ffmpeg', '-version'], 
                     stdout=subprocess.DEVNULL, 
                     stderr=subprocess.DEVNULL, 
                     check=True)
    except (subprocess.CalledProcessError, FileNotFoundError):
        raise RuntimeError("FFmpeg not found. Please install FFmpeg.")


def calculate_total_duration() -> float:
    """Total duration with transition overlap"""
    return GREY_DURATION + COLOR_DURATION - TRANSITION_DURATION


def generate_video(image_path: str, output_path: str = "grey_reveal.mp4", 
                   audio_path: Optional[str] = None, audio_volume: float = 0.3):
    """
    Generate grey-to-color reveal video:
    - Grey image with zoom-IN + "New prompt added..." text
    - Fade transition
    - Color image with zoom-OUT + "Grab it from the bio!" text
    """
    total_duration = calculate_total_duration()
    grey_frames = int(GREY_DURATION * FPS)
    color_frames = int(COLOR_DURATION * FPS)
    transition_offset = GREY_DURATION - TRANSITION_DURATION
    
    # Get script directory for font path
    script_dir = os.path.dirname(os.path.abspath(__file__))
    font_path = os.path.join(script_dir, "font", "roboto_bold.ttf").replace("\\", "/")
    # Escape colon in Windows path for FFmpeg (e.g., D: -> D\\:)
    font_path = font_path.replace(":", "\\:")
    
    # Use higher resolution for zoompan to avoid shake, then scale down
    ZP_WIDTH = WIDTH * 2
    ZP_HEIGHT = HEIGHT * 2
    
    # Text timing
    text1_start = 0.3
    text1_end = GREY_DURATION
    text2_start = GREY_DURATION
    text2_end = total_duration - 0.3
    
    # Filter: Grey clip with zoom-in, Color clip with zoom-out, then xfade, then texts
    filter_complex = (
        # GREY CLIP: Zoom-IN from 1.0 to 1.25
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
        
        # COLOR CLIP: Zoom-OUT from 1.25 back to 1.0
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
        
        # XFADE: Smooth fade transition from grey to color
        f"[grey][color]xfade=transition=fade:duration={TRANSITION_DURATION}:"
        f"offset={transition_offset}[xfaded];"
        
        # TEXT 1: "New prompt added..." - only on grey image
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
        
        # TEXT 2: "Grab it from the bio!" - on color reveal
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
    
    # Build FFmpeg command - use same image twice for two streams
    cmd = ['ffmpeg', '-y']
    cmd.extend(['-loop', '1', '-t', str(GREY_DURATION + 1), '-i', image_path])
    cmd.extend(['-loop', '1', '-t', str(COLOR_DURATION + 1), '-i', image_path])
    
    # Add audio if provided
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
    
    # Output settings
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
    
    print(f"\nGenerating grey-to-color reveal video...")
    print(f"  Grey phase: {GREY_DURATION}s with ZOOM-IN")
    print(f"  Text 1: 'New prompt added...' (0s - {GREY_DURATION}s)")
    print(f"  Transition: {TRANSITION_DURATION}s fade")
    print(f"  Color reveal: {COLOR_DURATION}s with ZOOM-OUT")
    print(f"  Text 2: 'Grab it from the bio!' ({GREY_DURATION}s - end)")
    print(f"  Font: Roboto Bold")
    print(f"  Total: {total_duration:.1f}s")
    print(f"  Output: {output_path}\n")
    
    try:
        result = subprocess.run(cmd, check=True, capture_output=True, text=True)
        print(f"[OK] Video generated successfully!")
        print(f"  Resolution: {WIDTH}x{HEIGHT}")
        print(f"  Effect: Grey + Text1 -> Fade -> Color + Text2")
        
    except subprocess.CalledProcessError as e:
        print(f"\n[ERROR] FFmpeg failed:")
        print(e.stderr)
        raise


def get_user_inputs():
    """Get image path and video type from user"""
    # Get script directory for music folder path
    script_dir = os.path.dirname(os.path.abspath(__file__))
    music_dir = os.path.join(script_dir, "music")
    
    print("=" * 50)
    print("   Grey-to-Color Reveal Video Generator")
    print("=" * 50)
    print("\nEffect:")
    print("  1. Grey image + 'New prompt added...'")
    print("  2. Smooth fade transition")
    print("  3. Color reveal + 'Grab it from the bio!'\n")
    
    # Get image path
    while True:
        path = input("Enter image path: ").strip().strip('"').strip("'")
        if not path:
            print("[!] Please provide an image path.")
            continue
        if not os.path.isfile(path):
            print(f"[X] File not found: {path}")
            continue
        break
    
    print(f"[OK] Image: {os.path.basename(path)}")
    
    # Default output filename
    output_path = "grey_reveal.mp4"
    
    # Get video type for music selection
    print(f"\nMusic folder: {music_dir}")
    video_type = input("Enter video type (1, 2, etc.) for music: ").strip()
    
    audio_path = None
    if video_type:
        try:
            video_type_num = int(video_type)
            audio_path = os.path.join(music_dir, f"music_{video_type_num}.mp3")
            if os.path.isfile(audio_path):
                print(f"[OK] Music: music_{video_type_num}.mp3")
            else:
                print(f"[!] Music file not found: music_{video_type_num}.mp3, continuing without music...")
                audio_path = None
        except ValueError:
            print("[!] Invalid video type, continuing without music...")
    
    return path, output_path, audio_path


if __name__ == "__main__":
    try:
        image_file, output_file, audio_file = get_user_inputs()
        print("\nValidating...")
        validate_inputs(image_file)
        generate_video(image_file, output_file, audio_file)
        
    except KeyboardInterrupt:
        print("\n[CANCELLED]")
        sys.exit(1)
    except Exception as e:
        print(f"\n[ERROR] {e}")
        sys.exit(1)