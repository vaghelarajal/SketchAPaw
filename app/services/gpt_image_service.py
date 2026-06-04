import openai
from openai import OpenAI
import time
import logging
from typing import Dict, Any
from pathlib import Path
from app.config import settings
from app.utils.errors import (
    OpenAIRateLimitError,
    OpenAIGenerationError,
    OpenAIContentPolicyError,
    UnknownError
)

logger = logging.getLogger(__name__)

# Configure OpenAI
client = OpenAI(api_key=settings.openai_api_key)


class GptImageService:
    """Service for GPT Image 1 generation using OpenAI"""
    
    @staticmethod
    def generate_portrait(
        pet_image_path: str,
        reference_image_path: str,
        prompt: str,
        size: str = "1024x1536",
        quality: str = "high",
        output_format: str = "webp",
        customer_id: str = None,
        job_id: str = None
    ) -> Dict[str, Any]:
        """
        Generate pet portrait using GPT Image 1
        
        Args:
            pet_image_path: Local path to customer's pet image
            reference_image_path: Local path to style reference image
            prompt: Generated prompt text
            size: Output image size
            quality: Image quality (high or auto)
            output_format: Output format (webp or png)
            customer_id: Optional customer identifier
            job_id: Optional job identifier
            
        Returns:
            Dictionary containing:
                - image_bytes: Generated image as bytes
                - model: Model used
                - usage: Usage information
                - raw_response_id: Response ID from OpenAI
                - output_format: Output format
                - generation_time_ms: Time taken to generate
                
        Raises:
            OpenAIRateLimitError: Rate limit exceeded
            OpenAIGenerationError: Generation failed
            OpenAIContentPolicyError: Content policy violation
            UnknownError: Unknown error
        """
        start_time = time.time()
        
        try:
            logger.info(f"Starting GPT Image generation - Job ID: {job_id}, Customer: {customer_id}")
            logger.info(f"Parameters - Size: {size}, Quality: {quality}, Format: {output_format}")
            logger.info(f"Prompt: {prompt[:200]}...")  # Log first 200 chars of prompt
            
            # Convert paths to Path objects for the OpenAI SDK
            pet_path = Path(pet_image_path)
            ref_path = Path(reference_image_path)
            
            # CRITICAL: Image order matters!
            # image[0] = customer pet photo
            # image[1] = style/reference image
            logger.info("Calling OpenAI API with image order: [pet_image, reference_image]")
            
            # Pass multiple images as a list of Path objects
            response = client.images.edit(
                model="gpt-image-1",
                image=[pet_path, ref_path],
                prompt=prompt,
                size=size,
                n=1
            )
            
            generation_time_ms = int((time.time() - start_time) * 1000)
            
            # Extract image data
            if not response.data or len(response.data) == 0:
                raise OpenAIGenerationError("No image data in OpenAI response")
            
            image_data = response.data[0]
            
            # Get image bytes from b64_json or url
            image_bytes = None
            if hasattr(image_data, 'b64_json') and image_data.b64_json:
                import base64
                image_bytes = base64.b64decode(image_data.b64_json)
            elif hasattr(image_data, 'url') and image_data.url:
                # Download from URL
                import httpx
                with httpx.Client() as http_client:
                    img_response = http_client.get(image_data.url)
                    img_response.raise_for_status()
                    image_bytes = img_response.content
            else:
                raise OpenAIGenerationError("No image data (b64_json or url) in response")
            
            # Convert to requested output format if needed (OpenAI returns PNG by default)
            if output_format and output_format.lower() != 'png':
                from PIL import Image
                import io
                
                # Load the image
                img = Image.open(io.BytesIO(image_bytes))
                
                # Convert to requested format
                output_buffer = io.BytesIO()
                if output_format.lower() == 'webp':
                    img.save(output_buffer, format='WEBP', quality=95)
                elif output_format.lower() == 'jpeg' or output_format.lower() == 'jpg':
                    # Convert RGBA to RGB if needed
                    if img.mode == 'RGBA':
                        img = img.convert('RGB')
                    img.save(output_buffer, format='JPEG', quality=95)
                else:
                    img.save(output_buffer, format=output_format.upper())
                
                image_bytes = output_buffer.getvalue()
                logger.info(f"Converted image from PNG to {output_format.upper()}")
            
            logger.info(f"Successfully generated portrait in {generation_time_ms}ms")
            
            result = {
                "image_bytes": image_bytes,
                "model": "gpt-image-1",
                "usage": {},  # GPT Image API doesn't return detailed usage yet
                "raw_response_id": getattr(response, 'id', None),
                "output_format": output_format,
                "generation_time_ms": generation_time_ms
            }
            
            return result
            
        except openai.RateLimitError as e:
            logger.error(f"OpenAI rate limit exceeded: {str(e)}")
            raise OpenAIRateLimitError(f"Rate limit exceeded. Please try again later.")
            
        except openai.BadRequestError as e:
            error_message = str(e)
            logger.error(f"OpenAI bad request: {error_message}")
            
            # Check if it's a content policy violation
            if "content_policy" in error_message.lower() or "safety" in error_message.lower():
                raise OpenAIContentPolicyError(
                    "The image content violates OpenAI's usage policies. "
                    "Please ensure your pet photo is appropriate."
                )
            
            raise OpenAIGenerationError(f"Invalid request: {error_message}")
            
        except openai.APIError as e:
            logger.error(f"OpenAI API error: {str(e)}")
            raise OpenAIGenerationError(f"OpenAI service error: {str(e)}")
            
        except openai.OpenAIError as e:
            logger.error(f"OpenAI error: {str(e)}")
            raise OpenAIGenerationError(f"Generation failed: {str(e)}")
            
        except Exception as e:
            logger.error(f"Unexpected error during generation: {str(e)}")
            raise UnknownError(f"Unexpected error: {str(e)}")
