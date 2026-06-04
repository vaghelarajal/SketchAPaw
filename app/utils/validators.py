from PIL import Image
from io import BytesIO
from typing import Tuple
from app.config import settings
from app.utils.errors import ImageValidationError


def validate_image_file(image_data: bytes, filename: str) -> Tuple[bool, str]:
    """
    Validate image file size and format
    
    Args:
        image_data: Raw image bytes
        filename: Original filename
        
    Returns:
        Tuple of (is_valid, error_message)
    """
    try:
        # Check file size
        if len(image_data) > settings.max_image_size_bytes:
            return False, f"Image size exceeds {settings.max_image_size_mb}MB limit"
        
        # Check if it's a valid image
        try:
            img = Image.open(BytesIO(image_data))
            img.verify()
        except Exception:
            return False, "Invalid or corrupted image file"
        
        # Re-open for format check (verify() closes the file)
        img = Image.open(BytesIO(image_data))
        
        # Check format
        image_format = img.format.lower() if img.format else ""
        if image_format not in settings.allowed_formats_list:
            return False, f"Image format must be one of: {', '.join(settings.allowed_formats_list)}"
        
        # Check dimensions (reasonable size check)
        width, height = img.size
        if width < 256 or height < 256:
            return False, "Image dimensions too small (minimum 256x256)"
        
        if width > 4096 or height > 4096:
            return False, "Image dimensions too large (maximum 4096x4096)"
        
        return True, ""
        
    except Exception as e:
        return False, f"Image validation error: {str(e)}"


def simple_pet_detection(image_data: bytes) -> bool:
    """
    Simple pet detection - checks if image looks like it could contain a pet
    For MVP, we do basic validation. Can be enhanced with ML models later.
    
    Args:
        image_data: Raw image bytes
        
    Returns:
        True if image passes basic checks
    """
    try:
        img = Image.open(BytesIO(image_data))
        
        # Basic heuristics for now:
        # 1. Image should not be too small
        width, height = img.size
        if width < 256 or height < 256:
            return False
        
        # 2. Image should have reasonable aspect ratio
        aspect_ratio = max(width, height) / min(width, height)
        if aspect_ratio > 5:  # Too stretched
            return False
        
        # For MVP, we'll accept any image that passes basic validation
        # TODO: Integrate YOLOv8 or similar for actual pet detection
        return True
        
    except Exception:
        return False
