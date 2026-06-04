import cloudinary
import cloudinary.uploader
from app.config import settings
from app.utils.errors import StorageUploadError
import logging
from datetime import datetime
import uuid

logger = logging.getLogger(__name__)

# Configure Cloudinary
cloudinary.config(
    cloud_name=settings.cloudinary_cloud_name,
    api_key=settings.cloudinary_api_key,
    api_secret=settings.cloudinary_api_secret,
    secure=True
)


class StorageService:
    """Service for uploading generated images to Cloudinary"""
    
    @staticmethod
    def upload_image(image_bytes: bytes, output_format: str = "webp") -> str:
        """
        Upload generated image to Cloudinary
        
        Args:
            image_bytes: Generated image bytes
            output_format: Image format (webp or png)
            
        Returns:
            Public CDN URL of uploaded image
            
        Raises:
            StorageUploadError: If upload fails
        """
        try:
            # Generate unique filename
            timestamp = datetime.utcnow().strftime("%Y%m%d_%H%M%S")
            unique_id = str(uuid.uuid4())[:8]
            filename = f"portrait_{timestamp}_{unique_id}"
            
            # Upload to Cloudinary
            logger.info(f"Uploading image to Cloudinary: {filename}")
            
            response = cloudinary.uploader.upload(
                image_bytes,
                folder="sketchapaw/portraits",
                public_id=filename,
                format=output_format,
                resource_type="image",
                overwrite=False,
                quality="auto:best",
                fetch_format="auto"
            )
            
            # Get secure URL
            secure_url = response.get("secure_url")
            if not secure_url:
                raise StorageUploadError("No URL returned from Cloudinary")
            
            logger.info(f"Successfully uploaded to Cloudinary: {secure_url}")
            return secure_url
            
        except Exception as e:
            logger.error(f"Failed to upload to Cloudinary: {str(e)}")
            raise StorageUploadError(f"Cloudinary upload failed: {str(e)}")
    
    @staticmethod
    def get_upload_metadata(cloudinary_response: dict) -> dict:
        """Extract relevant metadata from Cloudinary response"""
        return {
            "url": cloudinary_response.get("secure_url"),
            "public_id": cloudinary_response.get("public_id"),
            "format": cloudinary_response.get("format"),
            "width": cloudinary_response.get("width"),
            "height": cloudinary_response.get("height"),
            "bytes": cloudinary_response.get("bytes"),
            "created_at": cloudinary_response.get("created_at")
        }
