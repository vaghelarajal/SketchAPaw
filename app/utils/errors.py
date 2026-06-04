class SketchAPawError(Exception):
    """Base exception for SketchAPaw application"""
    
    def __init__(self, message: str, error_code: str):
        self.message = message
        self.error_code = error_code
        super().__init__(self.message)


class ImageDownloadError(SketchAPawError):
    """Raised when image download fails"""
    
    def __init__(self, message: str = "Failed to download image from URL"):
        super().__init__(message, "INVALID_IMAGE_URL")


class ImageValidationError(SketchAPawError):
    """Raised when image validation fails"""
    
    def __init__(self, message: str = "Image validation failed"):
        super().__init__(message, "IMAGE_VALIDATION_FAILED")


class PetDetectionError(SketchAPawError):
    """Raised when no pet is detected in the image"""
    
    def __init__(self, message: str = "No pet detected in the uploaded image"):
        super().__init__(message, "NO_PET_DETECTED")


class OpenAIRateLimitError(SketchAPawError):
    """Raised when OpenAI rate limit is exceeded"""
    
    def __init__(self, message: str = "OpenAI API rate limit exceeded"):
        super().__init__(message, "OPENAI_RATE_LIMIT")


class OpenAIGenerationError(SketchAPawError):
    """Raised when OpenAI generation fails"""
    
    def __init__(self, message: str = "Failed to generate portrait"):
        super().__init__(message, "OPENAI_GENERATION_FAILED")


class OpenAIContentPolicyError(SketchAPawError):
    """Raised when content violates OpenAI policy"""
    
    def __init__(self, message: str = "Content policy violation detected"):
        super().__init__(message, "OPENAI_CONTENT_POLICY_BLOCK")


class StorageUploadError(SketchAPawError):
    """Raised when storage upload fails"""
    
    def __init__(self, message: str = "Failed to upload image to storage"):
        super().__init__(message, "STORAGE_UPLOAD_FAILED")


class UnknownError(SketchAPawError):
    """Raised for unknown errors"""
    
    def __init__(self, message: str = "An unknown error occurred"):
        super().__init__(message, "UNKNOWN_ERROR")
