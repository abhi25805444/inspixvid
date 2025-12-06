# Video Generation API

Generate grey-to-color reveal videos with text overlays via a simple API.

## Features
- Grey-to-color reveal effect with zoom animations
- Text overlays: "New prompt added..." and "Grab it from the bio!"
- Background music support (music_1.mp3, music_2.mp3, etc.)
- Roboto Bold font

## Local Development

```bash
# Install dependencies
pip install -r requirements.txt

# Run server
uvicorn main:app --reload

# Server runs at http://localhost:8000
```

## API Endpoints

### Health Check
```
GET /
```

### Generate Video
```
POST /generate
Content-Type: application/json

{
  "image_url": "https://example.com/image.png",
  "video_type": 1
}
```

**Response:**
```json
{
  "success": true,
  "video_url": "/videos/abc123.mp4"
}
```

### Get Video
```
GET /videos/{filename}
```

## CURL Examples

### Generate Video
```bash
curl -X POST "http://localhost:8000/generate" \
  -H "Content-Type: application/json" \
  -d '{"image_url": "https://example.com/image.png", "video_type": 1}'
```

### Download Video
```bash
curl -O "http://localhost:8000/videos/abc123.mp4"
```

## Deploy to Render.com

1. Push this repo to GitHub
2. Go to [Render.com](https://render.com) and create a new **Web Service**
3. Connect your GitHub repo
4. Select **Docker** as the environment
5. Deploy!

Your API will be available at: `https://your-service-name.onrender.com`

### Production CURL Example
```bash
curl -X POST "https://your-service-name.onrender.com/generate" \
  -H "Content-Type: application/json" \
  -d '{"image_url": "https://example.com/image.png", "video_type": 1}'
```

## File Structure
```
├── main.py              # FastAPI application
├── requirements.txt     # Python dependencies
├── Dockerfile          # Docker configuration
├── render.yaml         # Render.com config
├── font/
│   └── roboto_bold.ttf # Font file
├── music/
│   ├── music_1.mp3     # Background music type 1
│   └── music_2.mp3     # Background music type 2
├── videos/             # Generated videos (auto-created)
└── temp/               # Temporary files (auto-created)
```
