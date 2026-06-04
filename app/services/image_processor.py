import httpx
import tempfile
import os
from typing import Tuple
from app.utils.errors import ImageDownloadError, ImageValidationError, PetDetectionError
from app.utils.validators import validate_image_file, simple_pet_detection
import logging

logger = logging.getLogger(__name__)


class ImageProcessor:
    """Service for downloading and validating images"""
    
    @staticmethod
    async def download_image(url_or_path: str) -> bytes:
        """
        Download image from URL or load from local file path
        
        Args:
            url_or_path: Image URL or local file path
            
        Returns:
            Image bytes
            
        Raises:
            ImageDownloadError: If download/load fails
        """
        # Check if it's a local file path
        if os.path.exists(url_or_path):
            try:
                logger.info(f"Loading image from local path: {url_or_path}")
                with open(url_or_path, 'rb') as f:
                    return f.read()
            except Exception as e:
                logger.error(f"Failed to read local file {url_or_path}: {str(e)}")
                raise ImageDownloadError(f"Failed to read local file: {str(e)}")
        
        # Otherwise, treat it as a URL
        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                response = await client.get(url_or_path)
                response.raise_for_status()
                
                # Check content type
                content_type = response.headers.get("content-type", "")
                if not content_type.startswith("image/"):
                    raise ImageDownloadError(f"URL does not point to an image (content-type: {content_type})")
                
                return response.content
                
        except httpx.HTTPError as e:
            logger.error(f"Failed to download image from {url_or_path}: {str(e)}")
            raise ImageDownloadError(f"Failed to download image: {str(e)}")
        except Exception as e:
            logger.error(f"Unexpected error downloading image: {str(e)}")
            raise ImageDownloadError(f"Unexpected download error: {str(e)}")
    
    @staticmethod
    def validate_image(image_data: bytes, filename: str, check_for_pet: bool = True) -> None:
        """
        Validate image data
        
        Args:
            image_data: Raw image bytes
            filename: Original filename
            check_for_pet: Whether to run pet detection
            
        Raises:
            ImageValidationError: If validation fails
            PetDetectionError: If no pet detected
        """
        # Validate file format and size
        is_valid, error_message = validate_image_file(image_data, filename)
        if not is_valid:
            raise ImageValidationError(error_message)
        
        # Pet detection (only for customer pet images)
        if check_for_pet:
            if not simple_pet_detection(image_data):
                raise PetDetectionError("No pet detected in the image. Please upload a clear photo of your pet.")
    
    @staticmethod
    async def download_and_validate(
        url_or_path: str, 
        is_pet_image: bool = True
    ) -> Tuple[bytes, str]:
        """
        Download/load and validate an image from URL or local path
        
        Args:
            url_or_path: Image URL or local file path
            is_pet_image: Whether this is a pet image (triggers pet detection)
            
        Returns:
            Tuple of (image_bytes, temp_file_path)
        """
        # Download or load image
        image_data = await ImageProcessor.download_image(url_or_path)
        
        # Validate image
        ImageProcessor.validate_image(
            image_data, 
            filename=url_or_path.split("/")[-1] if "/" in url_or_path else os.path.basename(url_or_path),
            check_for_pet=is_pet_image
        )
        
        # Save to temporary file
        temp_file = tempfile.NamedTemporaryFile(delete=False, suffix=".png")
        temp_file.write(image_data)
        temp_file.close()
        
        logger.info(f"Downloaded and validated image: {temp_file.name}")
        return image_data, temp_file.name
    
    @staticmethod
    def cleanup_temp_file(file_path: str) -> None:
        """Clean up temporary file"""
        try:
            if os.path.exists(file_path):
                os.unlink(file_path)
                logger.info(f"Cleaned up temp file: {file_path}")
        except Exception as e:
            logger.warning(f"Failed to cleanup temp file {file_path}: {str(e)}")
