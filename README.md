# SketchAPaw Backend - AI Pet Portrait Generation Service

## Overview

This is the core AI image generation service for SketchAPaw. It transforms customer-uploaded pet photos into custom digital artwork using OpenAI's GPT Image 1 API.

## Features

- ✅ **Multi-pet support** - Handles single and multiple pets in one photo
- ✅ **Image validation** - Size, format, and basic pet detection
- ✅ **Multiple artwork styles** - Watercolor, Black & White, Pop Art, Abstract, etc.
- ✅ **Dynamic prompt generation** - Based on style, personalization, and decorations
- ✅ **Cloud storage** - Automatic upload to Cloudinary
- ✅ **Error handling** - Comprehensive error codes and messages
- ✅ **FastAPI** - Modern, fast, async API framework

## Tech Stack

- **FastAPI** - Web framework
- **OpenAI GPT Image 1** - AI image generation
- **Cloudinary** - Image storage and CDN
- **Pillow** - Image processing
- **Pydantic** - Data validation

## Installation

### 1. Clone the repository

```bash
git clone <repository-url>
cd SketchAPaw
```

### 2. Install `uv` (Modern Python Package Manager)

```bash
# Windows (PowerShell)
powershell -c "irm https://astral.sh/uv/install.ps1 | iex"

# Or via pip
pip install uv
```

### 3. Install dependencies and create virtual environment

```bash
# One command does it all! (10-100x faster than pip)
uv sync
```

This automatically:
- Creates `.venv` virtual environment
- Installs all dependencies from `pyproject.toml`
- Generates `uv.lock` file for reproducible builds


### 4. Set up environment variables

Create a `.env` file in the root directory:

```bash
cp .env.example .env
```

Edit `.env` and add your credentials:

```env
# OpenAI Configuration
OPENAI_API_KEY=sk-your-openai-key-here

# Cloudinary Configuration
CLOUDINARY_CLOUD_NAME=your-cloud-name
CLOUDINARY_API_KEY=your-cloudinary-api-key
CLOUDINARY_API_SECRET=your-cloudinary-api-secret

# Image Processing Configuration
MAX_IMAGE_SIZE_MB=10
ALLOWED_IMAGE_FORMATS=jpg,jpeg,png,webp

# API Configuration
API_HOST=0.0.0.0
API_PORT=8000
DEBUG=True
```

## Running the Server

```bash
# Development mode (with auto-reload) - NEW UV WAY
uv run uvicorn app.main:app --reload --host 0.0.0.0 --port 8000

# Or use the app entrypoint
uv run python app/main.py
```

The API will be available at: `http://localhost:8000`

API documentation: `http://localhost:8000/docs`

**Why `uv run`?**
- Automatically uses the project's virtual environment
- No need to manually activate venv
- Faster and more reliable

## API Endpoints

### Health Check
```
GET /health
```

### Generate Portrait
```
POST /api/generate-portrait
```

**Request Body:**
```json
{
  "pet_image_url": "https://example.com/pet.jpg",
  "reference_image_url": "https://example.com/reference.jpg",
  "style": "Watercolor Illustration",
  "background_collection": "Memorial Collection",
  "personalization": {
    "pet_names": ["Max", "Bella"],
    "name_placement": "bottom",
    "font_style": "elegant"
  },
  "decorations": ["flower_crown"],
  "accessories": [],
  "size": "1024x1536",
  "quality": "high",
  "output_format": "webp",
  "customer_id": "optional",
  "job_id": "optional"
}
```

**Response:**
```json
{
  "success": true,
  "output_url": "https://res.cloudinary.com/.../portrait.webp",
  "model": "gpt-image-1",
  "prompt_used": "Use Image 1 as the primary...",
  "metadata": {
    "size": "1024x1536",
    "format": "webp",
    "generation_time_ms": 3500,
    "style": "Watercolor Illustration",
    "job_id": "uuid"
  }
}
```

## Supported Styles

- Black & White Sketch
- Palette Knife
- Watercolor Illustration
- Post-Impressionism
- Neo-Expressionism
- Abstract
- Pop Art

## Supported Background Collections

- Classic White
- Watercolor Splash
- Memorial Collection
- Holiday Collection
- Beach & Coastal
- Floral & Garden
- Home Decor Collection

## Error Codes

- `INVALID_IMAGE_URL` - Failed to download image
- `IMAGE_VALIDATION_FAILED` - Invalid image format or size
- `NO_PET_DETECTED` - No pet found in uploaded image
- `OPENAI_RATE_LIMIT` - Rate limit exceeded
- `OPENAI_GENERATION_FAILED` - Generation failed
- `OPENAI_CONTENT_POLICY_BLOCK` - Content policy violation
- `STORAGE_UPLOAD_FAILED` - Cloudinary upload failed
- `UNKNOWN_ERROR` - Unknown error occurred

## Project Structure

```
sketchapaw-backend/
├── app/
│   ├── api/
│   │   └── routes.py           # API endpoints
│   ├── models/
│   │   └── schemas.py          # Pydantic models
│   ├── services/
│   │   ├── gpt_image_service.py    # OpenAI integration
│   │   ├── image_processor.py      # Image validation
│   │   ├── prompt_builder.py       # Prompt generation
│   │   └── storage_service.py      # Cloudinary upload
│   ├── utils/
│   │   ├── errors.py           # Custom exceptions
│   │   └── validators.py       # Validation helpers
│   ├── config.py               # Configuration
│   └── main.py                 # FastAPI app
├── .env                        # Environment variables
├── requirements.txt            # Dependencies
└── README.md
```

## How It Works

1. **Frontend calls API** with pet image URL and reference image URL
2. **Backend downloads** both images and validates them
3. **Validates** size, format, and runs basic pet detection
4. **Builds dynamic prompt** based on style, personalization, etc.
5. **Calls OpenAI GPT Image 1** with:
   - Image 1 = Customer's pet photo
   - Image 2 = Style reference
6. **Receives generated artwork** from OpenAI
7. **Uploads to Cloudinary** for permanent storage
8. **Returns CDN URL** to frontend

## Important Notes

### Image Order
**CRITICAL**: When calling OpenAI, images MUST be in this order:
- `image[0]` = Customer's pet photo (can contain multiple pets)
- `image[1]` = Style/reference image

The prompt explicitly tells the AI that Image 1 is the subject and Image 2 is style reference only.

### Multi-Pet Support
The system automatically handles multiple pets in a single photo. The prompt instructs the AI to:
- Include every clearly visible pet from Image 1
- Preserve each pet's species, coat color, markings, etc.

## Development Notes

- No database integration yet (coming with Shopify integration)
- JWT authentication will be added later
- Pet detection is basic for now (can be enhanced with YOLOv8)
- All images are stored in Cloudinary's `sketchapaw/portraits` folder

## License

Confidential - SketchAPaw MVP
