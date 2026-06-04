from pydantic import BaseModel, HttpUrl, Field
from typing import Optional, List, Literal
from enum import Enum


class ArtworkStyle(str, Enum):
    """Available artwork styles"""
    BLACK_WHITE = "Black & White Sketch"
    PALETTE_KNIFE = "Palette Knife"
    WATERCOLOR = "Watercolor Illustration"
    POST_IMPRESSIONISM = "Post-Impressionism"
    NEO_EXPRESSIONISM = "Neo-Expressionism"
    ABSTRACT = "Abstract"
    POP_ART = "Pop Art"


class BackgroundCollection(str, Enum):
    """Available background collections"""
    CLASSIC_WHITE = "Classic White"
    WATERCOLOR_SPLASH = "Watercolor Splash"
    MEMORIAL = "Memorial Collection"
    HOLIDAY = "Holiday Collection"
    BEACH_COASTAL = "Beach & Coastal"
    FLORAL_GARDEN = "Floral & Garden"
    HOME_DECOR = "Home Decor Collection"


class NamePlacement(str, Enum):
    """Pet name placement options"""
    TOP = "top"
    BOTTOM = "bottom"


class PersonalizationOptions(BaseModel):
    """Personalization options for the portrait"""
    pet_names: Optional[List[str]] = None
    name_placement: Optional[NamePlacement] = NamePlacement.BOTTOM
    font_style: Optional[str] = "elegant"
    decorative_symbols: Optional[List[str]] = None


class PetReferencePair(BaseModel):
    """Single pet-reference pair for batch processing with per-pet customization"""
    pet_image_url: str = Field(..., description="URL or local file path of pet image")
    reference_image_url: str = Field(..., description="URL or local file path of reference image")
    pet_name: Optional[str] = None
    
    # Per-pet customization (overrides global settings)
    style: Optional[ArtworkStyle] = Field(None, description="Artwork style for this pet (overrides global)")
    background_collection: Optional[BackgroundCollection] = Field(None, description="Background for this pet (overrides global)")
    decorations: Optional[List[str]] = Field(None, description="Decorations for this pet (overrides global)")
    accessories: Optional[List[str]] = Field(None, description="Accessories for this pet (overrides global)")
    name_placement: Optional[NamePlacement] = Field(None, description="Name placement for this pet (overrides global)")
    font_style: Optional[str] = Field(None, description="Font style for this pet (overrides global)")


class GeneratePortraitRequest(BaseModel):
    """Request schema for portrait generation - supports both single and batch"""
    # Single pet mode (backward compatible)
    pet_image_url: Optional[str] = Field(None, description="URL or local file path of pet image (single mode)")
    reference_image_url: Optional[str] = Field(None, description="URL or local file path of reference image (single mode)")
    
    # Batch mode
    pets: Optional[List[PetReferencePair]] = Field(None, description="List of pet-reference pairs (batch mode)")
    
    # Common fields
    style: Optional[ArtworkStyle] = Field(None, description="Artwork style to apply (required for single mode, optional for batch if each pet has style)")
    background_collection: Optional[BackgroundCollection] = BackgroundCollection.CLASSIC_WHITE
    personalization: Optional[PersonalizationOptions] = None
    decorations: Optional[List[str]] = Field(default=None, description="Decorations like flower_crown, bling_collar")
    accessories: Optional[List[str]] = Field(default=None, description="Accessories like bandana, collar")
    size: Literal["1024x1536", "1536x1024", "1024x1024"] = "1024x1536"
    quality: Literal["high", "auto"] = "high"
    output_format: Literal["webp", "png"] = "webp"
    customer_id: Optional[str] = None
    job_id: Optional[str] = None
    
    def model_post_init(self, __context):
        """Validate after model initialization"""
        # Check if batch mode
        is_batch = self.pets is not None and len(self.pets) > 0
        # Check if single mode
        is_single = self.pet_image_url is not None and self.reference_image_url is not None
        
        if not is_batch and not is_single:
            raise ValueError("Must provide either 'pet_image_url' + 'reference_image_url' (single mode) OR 'pets' array (batch mode)")
        
        if is_batch and is_single:
            raise ValueError("Cannot use both single mode and batch mode. Choose one: 'pet_image_url' + 'reference_image_url' OR 'pets' array")
        
        # For single mode, style is required
        if is_single and self.style is None:
            raise ValueError("'style' field is required for single mode")
        
        # For batch mode, either global style OR all pets must have their own style
        if is_batch:
            if self.style is None:
                # Check if all pets have their own style
                for idx, pet in enumerate(self.pets):
                    if pet.style is None:
                        raise ValueError(f"Pet at index {idx} is missing 'style' field. Either provide global 'style' or ensure all pets have their own 'style'")
    
    def is_batch_mode(self) -> bool:
        """Check if this is a batch request"""
        return self.pets is not None and len(self.pets) > 0


class GeneratePortraitResponse(BaseModel):
    """Response schema for portrait generation"""
    success: bool
    output_url: Optional[str] = None
    model: str = "gpt-image-1"
    prompt_used: Optional[str] = None
    metadata: Optional[dict] = None
    error_code: Optional[str] = None
    error_message: Optional[str] = None


class HealthCheckResponse(BaseModel):
    """Health check response"""
    status: str
    service: str
    version: str


class BatchGeneratePortraitRequest(BaseModel):
    """Request schema for batch portrait generation"""
    pets: List[PetReferencePair] = Field(..., description="List of pet-reference pairs")
    style: ArtworkStyle = Field(..., description="Artwork style to apply to all")
    background_collection: Optional[BackgroundCollection] = BackgroundCollection.CLASSIC_WHITE
    name_placement: Optional[NamePlacement] = NamePlacement.BOTTOM
    font_style: Optional[str] = "elegant"
    decorations: Optional[List[str]] = None
    accessories: Optional[List[str]] = None
    size: Literal["1024x1536", "1536x1024", "1024x1024"] = "1024x1536"
    quality: Literal["high", "auto"] = "high"
    output_format: Literal["webp", "png"] = "webp"
    customer_id: Optional[str] = None
    
    class Config:
        from app.models.schemas import PersonalizationOptions
        json_schema_extra = {
            "example": {
                "pets": [
                    {
                        "pet_image_url": "https://example.com/dog1.jpg",
                        "reference_image_url": "https://example.com/style1.jpg",
                        "pet_name": "Max"
                    },
                    {
                        "pet_image_url": "https://example.com/dog2.jpg",
                        "reference_image_url": "https://example.com/style2.jpg",
                        "pet_name": "Bella"
                    }
                ],
                "style": "Watercolor Illustration",
                "size": "1024x1536"
            }
        }


class SinglePortraitResult(BaseModel):
    """Result for a single portrait generation"""
    success: bool
    pet_image_url: str
    output_url: Optional[str] = None
    error_code: Optional[str] = None
    error_message: Optional[str] = None
    generation_time_ms: Optional[int] = None


class BatchGeneratePortraitResponse(BaseModel):
    """Response schema for batch portrait generation"""
    success: bool
    total_pets: int
    successful: int
    failed: int
    results: List[SinglePortraitResult]
    total_time_ms: int



class StagedUploadRequest(BaseModel):
    """Request schema for staged upload"""
    filename: str = Field(..., description="Name of the file to upload")
    mime_type: str = Field(..., description="MIME type (image/jpeg, image/png, image/webp)")
    size_bytes: int = Field(..., description="File size in bytes", gt=0)
    role: str = Field(..., description="Purpose of upload (pet_photo, reference_image)")
    
    class Config:
        json_schema_extra = {
            "example": {
                "filename": "my-dog.jpg",
                "mime_type": "image/jpeg",
                "size_bytes": 524288,
                "role": "pet_photo"
            }
        }


class StagedUploadParameter(BaseModel):
    """Upload parameter from Shopify"""
    name: str
    value: str


class StagedUploadResponse(BaseModel):
    """Response schema for staged upload"""
    success: bool
    upload_url: Optional[str] = None
    resource_url: Optional[str] = None
    parameters: Optional[List[StagedUploadParameter]] = None
    error: Optional[str] = None
