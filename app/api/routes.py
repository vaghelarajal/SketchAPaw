from fastapi import APIRouter, HTTPException, status, Request
from typing import Union
from app.models.schemas import (
    GeneratePortraitRequest,
    GeneratePortraitResponse,
    BatchGeneratePortraitRequest,
    BatchGeneratePortraitResponse,
    SinglePortraitResult,
    HealthCheckResponse,
    StagedUploadRequest,
    StagedUploadResponse,
    StagedUploadParameter
)
from app.services.image_processor import ImageProcessor
from app.services.prompt_builder import PromptBuilder
from app.services.gpt_image_service import GptImageService
from app.services.storage_service import StorageService
from app.services.shopify.graphql_client import get_graphql_client
from app.services.shopify.token_manager import get_token_manager
from app.services.shopify import queries as shopify_queries
from app.services.shopify import metaobject_setup
from app.services.shopify import metaobject_service
from app.services.shopify import metaobject_definitions as defs
from app.utils.errors import SketchAPawError
import logging
import uuid
import time
import json
from datetime import datetime

logger = logging.getLogger(__name__)

router = APIRouter()


@router.get("/health", response_model=HealthCheckResponse)
async def health_check():
    """
    Health check endpoint (deprecated - use /healthz)
    Kept for backward compatibility
    """
    return HealthCheckResponse(
        status="healthy",
        service="SketchAPaw Backend",
        version="1.0.0"
    )


@router.get("/healthz")
async def liveness_check():
    """
    Liveness probe - checks if the application is running
    Used by Kubernetes/Docker health checks
    Returns 200 if app is alive
    """
    return {
        "status": "alive",
        "service": "SketchAPaw Backend",
        "version": "1.0.0"
    }


@router.get("/readyz")
async def readiness_check():
    """
    Readiness probe - checks if the application is ready to serve traffic
    Verifies critical dependencies (OpenAI, Cloudinary)
    Returns 200 if ready, 503 if not ready
    """
    checks = {
        "openai": "unknown",
        "cloudinary": "unknown"
    }
    
    all_ready = True
    
    # Check OpenAI API key is configured
    try:
        from app.config import settings
        if settings.openai_api_key and len(settings.openai_api_key) > 20:
            checks["openai"] = "configured"
        else:
            checks["openai"] = "not_configured"
            all_ready = False
    except Exception as e:
        checks["openai"] = f"error: {str(e)}"
        all_ready = False
    
    # Check Cloudinary is configured
    try:
        if settings.cloudinary_cloud_name and settings.cloudinary_api_key:
            checks["cloudinary"] = "configured"
        else:
            checks["cloudinary"] = "not_configured"
            all_ready = False
    except Exception as e:
        checks["cloudinary"] = f"error: {str(e)}"
        all_ready = False
    
    status_code = 200 if all_ready else 503
    
    from fastapi import Response
    return Response(
        content=json.dumps({
            "status": "ready" if all_ready else "not_ready",
            "service": "SketchAPaw Backend",
            "version": "1.0.0",
            "checks": checks
        }),
        status_code=status_code,
        media_type="application/json"
    )


@router.post("/api/generate-portrait")
async def generate_portrait(request: GeneratePortraitRequest):
    """
    Generate custom pet portrait(s) using GPT Image 1
    
    SUPPORTS TWO MODES:
    
    1. SINGLE MODE (backward compatible):
       Provide: pet_image_url + reference_image_url
       Returns: GeneratePortraitResponse with single output_url
    
    2. BATCH MODE:
       Provide: pets array with multiple pet-reference pairs
       Returns: BatchGeneratePortraitResponse with multiple output URLs
    
    This endpoint automatically detects the mode and routes accordingly.
    """
    
    # Detect mode and route to appropriate handler
    if request.is_batch_mode():
        # BATCH MODE: Process multiple pets
        return await _handle_batch_mode(request)
    else:
        # SINGLE MODE: Process one pet
        return await _handle_single_mode(request)


async def _handle_single_mode(request: GeneratePortraitRequest) -> GeneratePortraitResponse:
    """Handle single pet portrait generation"""
    job_id = request.job_id or str(uuid.uuid4())
    pet_image_path = None
    reference_image_path = None
    
    try:
        logger.info(f"Starting SINGLE portrait generation - Job ID: {job_id}")
        logger.info(f"Request: Style={request.style.value}, Size={request.size}, Quality={request.quality}")
        
        # Step 1: Download/load and validate pet image
        logger.info("Step 1: Downloading/loading and validating pet image...")
        _, pet_image_path = await ImageProcessor.download_and_validate(
            request.pet_image_url,
            is_pet_image=True  # Run pet detection
        )
        
        # Step 2: Download/load and validate reference image
        logger.info("Step 2: Downloading/loading and validating reference image...")
        _, reference_image_path = await ImageProcessor.download_and_validate(
            request.reference_image_url,
            is_pet_image=False  # Skip pet detection for reference
        )
        
        # Step 3: Build prompt
        logger.info("Step 3: Building prompt...")
        prompt = PromptBuilder.build_prompt(
            style=request.style,
            background=request.background_collection,
            personalization=request.personalization,
            decorations=request.decorations,
            accessories=request.accessories
        )
        logger.info(f"Generated prompt: {prompt[:200]}...")
        
        # Step 4: Generate portrait with GPT Image 1
        logger.info("Step 4: Calling OpenAI GPT Image 1...")
        generation_result = GptImageService.generate_portrait(
            pet_image_path=pet_image_path,
            reference_image_path=reference_image_path,
            prompt=prompt,
            size=request.size,
            quality=request.quality,
            output_format=request.output_format,
            customer_id=request.customer_id,
            job_id=job_id
        )
        
        # Step 5: Upload to Cloudinary
        logger.info("Step 5: Uploading to Cloudinary...")
        output_url = StorageService.upload_image(
            image_bytes=generation_result["image_bytes"],
            output_format=request.output_format
        )
        
        # Cleanup temp files
        ImageProcessor.cleanup_temp_file(pet_image_path)
        ImageProcessor.cleanup_temp_file(reference_image_path)
        
        # Build response
        logger.info(f"Successfully generated portrait: {output_url}")
        return GeneratePortraitResponse(
            success=True,
            output_url=output_url,
            model=generation_result["model"],
            prompt_used=prompt,
            metadata={
                "size": request.size,
                "format": request.output_format,
                "generation_time_ms": generation_result["generation_time_ms"],
                "style": request.style.value,
                "job_id": job_id
            }
        )
        
    except SketchAPawError as e:
        # Cleanup temp files on error
        if pet_image_path:
            ImageProcessor.cleanup_temp_file(pet_image_path)
        if reference_image_path:
            ImageProcessor.cleanup_temp_file(reference_image_path)
        
        logger.error(f"Portrait generation failed - Job ID: {job_id}, Error: {e.error_code} - {e.message}")
        
        return GeneratePortraitResponse(
            success=False,
            error_code=e.error_code,
            error_message=e.message
        )
        
    except Exception as e:
        # Cleanup temp files on error
        if pet_image_path:
            ImageProcessor.cleanup_temp_file(pet_image_path)
        if reference_image_path:
            ImageProcessor.cleanup_temp_file(reference_image_path)
        
        logger.error(f"Unexpected error - Job ID: {job_id}: {str(e)}", exc_info=True)
        
        return GeneratePortraitResponse(
            success=False,
            error_code="UNKNOWN_ERROR",
            error_message=f"An unexpected error occurred: {str(e)}"
        )


async def _handle_batch_mode(request: GeneratePortraitRequest) -> BatchGeneratePortraitResponse:
    """Handle batch portrait generation (multiple pets)"""
    start_time = time.time()
    batch_id = request.job_id or str(uuid.uuid4())
    
    logger.info(f"Starting BATCH portrait generation - Batch ID: {batch_id}, Total pets: {len(request.pets)}")
    
    results = []
    successful = 0
    failed = 0
    
    for idx, pet_pair in enumerate(request.pets, 1):
        logger.info(f"Processing pet {idx}/{len(request.pets)} - Batch ID: {batch_id}")
        
        pet_image_path = None
        reference_image_path = None
        pet_start_time = time.time()
        
        try:
            # Step 1: Download and validate pet image
            logger.info(f"Pet {idx}: Downloading pet image...")
            _, pet_image_path = await ImageProcessor.download_and_validate(
                pet_pair.pet_image_url,
                is_pet_image=True
            )
            
            # Step 2: Download and validate reference image
            logger.info(f"Pet {idx}: Downloading reference image...")
            _, reference_image_path = await ImageProcessor.download_and_validate(
                pet_pair.reference_image_url,
                is_pet_image=False
            )
            
            # Step 3: Build prompt with pet-specific settings (per-pet overrides global)
            # Use per-pet settings if provided, otherwise use global settings
            pet_style = pet_pair.style if pet_pair.style else request.style
            pet_background = pet_pair.background_collection if pet_pair.background_collection else request.background_collection
            pet_decorations = pet_pair.decorations if pet_pair.decorations is not None else request.decorations
            pet_accessories = pet_pair.accessories if pet_pair.accessories is not None else request.accessories
            
            personalization = None
            if pet_pair.pet_name:
                from app.models.schemas import PersonalizationOptions, NamePlacement
                pet_name_placement = pet_pair.name_placement if pet_pair.name_placement else (request.personalization.name_placement if request.personalization else NamePlacement.BOTTOM)
                pet_font_style = pet_pair.font_style if pet_pair.font_style else (request.personalization.font_style if request.personalization else "elegant")
                
                personalization = PersonalizationOptions(
                    pet_names=[pet_pair.pet_name],
                    name_placement=pet_name_placement,
                    font_style=pet_font_style
                )
            elif request.personalization:
                personalization = request.personalization
            
            prompt = PromptBuilder.build_prompt(
                style=pet_style,
                background=pet_background,
                personalization=personalization,
                decorations=pet_decorations,
                accessories=pet_accessories
            )
            
            logger.info(f"Pet {idx}: Using style={pet_style.value}, decorations={pet_decorations}, accessories={pet_accessories}")
            
            # Step 4: Generate portrait
            logger.info(f"Pet {idx}: Calling OpenAI GPT Image 1...")
            generation_result = GptImageService.generate_portrait(
                pet_image_path=pet_image_path,
                reference_image_path=reference_image_path,
                prompt=prompt,
                size=request.size,
                quality=request.quality,
                output_format=request.output_format,
                customer_id=request.customer_id,
                job_id=f"{batch_id}_pet_{idx}"
            )
            
            # Step 5: Upload to Cloudinary
            logger.info(f"Pet {idx}: Uploading to Cloudinary...")
            output_url = StorageService.upload_image(
                image_bytes=generation_result["image_bytes"],
                output_format=request.output_format
            )
            
            # Cleanup
            ImageProcessor.cleanup_temp_file(pet_image_path)
            ImageProcessor.cleanup_temp_file(reference_image_path)
            
            # Success result
            pet_time = int((time.time() - pet_start_time) * 1000)
            results.append(SinglePortraitResult(
                success=True,
                pet_image_url=pet_pair.pet_image_url,
                output_url=output_url,
                generation_time_ms=pet_time
            ))
            successful += 1
            
            logger.info(f"Pet {idx}: SUCCESS - {output_url}")
            
        except SketchAPawError as e:
            # Cleanup on error
            if pet_image_path:
                ImageProcessor.cleanup_temp_file(pet_image_path)
            if reference_image_path:
                ImageProcessor.cleanup_temp_file(reference_image_path)
            
            # Error result
            results.append(SinglePortraitResult(
                success=False,
                pet_image_url=pet_pair.pet_image_url,
                error_code=e.error_code,
                error_message=e.message
            ))
            failed += 1
            
            logger.error(f"Pet {idx}: FAILED - {e.error_code}: {e.message}")
            
        except Exception as e:
            # Cleanup on error
            if pet_image_path:
                ImageProcessor.cleanup_temp_file(pet_image_path)
            if reference_image_path:
                ImageProcessor.cleanup_temp_file(reference_image_path)
            
            # Error result
            results.append(SinglePortraitResult(
                success=False,
                pet_image_url=pet_pair.pet_image_url,
                error_code="UNKNOWN_ERROR",
                error_message=str(e)
            ))
            failed += 1
            
            logger.error(f"Pet {idx}: FAILED - {str(e)}")
    
    total_time = int((time.time() - start_time) * 1000)
    
    logger.info(f"Batch complete - Batch ID: {batch_id}, Success: {successful}, Failed: {failed}, Total time: {total_time}ms")
    
    return BatchGeneratePortraitResponse(
        success=(failed == 0),
        total_pets=len(request.pets),
        successful=successful,
        failed=failed,
        results=results,
        total_time_ms=total_time
    )




# ============================================================================
# SHOPIFY INTEGRATION TEST ENDPOINTS (BE-02)
# ============================================================================

@router.get("/shopify/test/scopes")
async def test_shopify_scopes():
    """
    Test endpoint: Query current app installation access scopes.
    
    This verifies:
    - Token manager can get a valid token
    - GraphQL client can execute queries
    - App has the expected scopes granted
    
    Returns:
        dict: App installation info with granted scopes
    """
    try:
        client = get_graphql_client()
        result = await client.execute(
            shopify_queries.GET_APP_SCOPES,
            operation_name="GetAppScopes"
        )
        
        return {
            "success": True,
            "data": result
        }
    
    except Exception as e:
        logger.error(f"Failed to query scopes: {e}")
        raise HTTPException(
            status_code=500,
            detail=f"Failed to query Shopify scopes: {str(e)}"
        )


@router.get("/shopify/test/metaobjects")
async def test_shopify_metaobjects():
    """
    Test endpoint: Query metaobject definitions.
    
    This verifies:
    - Can query metaobject schema
    - Rate limiting works correctly
    - Response parsing works
    
    Returns:
        dict: Metaobject definitions (first 5)
    """
    try:
        client = get_graphql_client()
        result = await client.execute(
            shopify_queries.GET_METAOBJECT_DEFINITIONS,
            variables={"first": 5},
            operation_name="GetMetaobjectDefinitions"
        )
        
        return {
            "success": True,
            "data": result
        }
    
    except Exception as e:
        logger.error(f"Failed to query metaobjects: {e}")
        raise HTTPException(
            status_code=500,
            detail=f"Failed to query metaobjects: {str(e)}"
        )


@router.get("/shopify/test/shop")
async def test_shopify_shop():
    """
    Test endpoint: Query shop information.
    
    Returns:
        dict: Shop name, email, domain, plan
    """
    try:
        client = get_graphql_client()
        result = await client.execute(
            shopify_queries.GET_SHOP_INFO,
            operation_name="GetShopInfo"
        )
        
        return {
            "success": True,
            "data": result
        }
    
    except Exception as e:
        logger.error(f"Failed to query shop: {e}")
        raise HTTPException(
            status_code=500,
            detail=f"Failed to query shop info: {str(e)}"
        )


@router.get("/shopify/token/info")
async def get_token_info():
    """
    Get information about the current access token.
    
    Security: Only returns metadata, never the actual token.
    
    Returns:
        dict: Token status (has_token, is_expired, expires_in_seconds, etc.)
    """
    token_manager = get_token_manager()
    info = token_manager.get_token_info()
    
    return {
        "success": True,
        "token_info": info
    }


@router.post("/shopify/token/refresh")
async def force_token_refresh():
    """
    Force refresh the access token.
    
    Useful for testing or recovery from token issues.
    Security: Never returns the actual token.
    
    Returns:
        dict: New token info (masked)
    """
    try:
        token_manager = get_token_manager()
        await token_manager.force_refresh()
        info = token_manager.get_token_info()
        
        return {
            "success": True,
            "message": "Token refreshed successfully",
            "token_info": info
        }
    
    except Exception as e:
        logger.error(f"Failed to refresh token: {e}")
        raise HTTPException(
            status_code=500,
            detail=f"Token refresh failed: {str(e)}"
        )


@router.get("/shopify/stats")
async def get_shopify_stats():
    """
    Get GraphQL client statistics for monitoring.
    
    Returns:
        dict: Total queries, retries, throttle waits, token info
    """
    client = get_graphql_client()
    stats = client.get_stats()
    
    return {
        "success": True,
        "stats": stats
    }



# ============================================================================
# SHOPIFY APP PROXY TEST ENDPOINTS (BE-03)
# ============================================================================

@router.get("/shopify/proxy/api/test")
async def test_app_proxy(request: Request):
    """
    Test endpoint for Shopify app proxy signature verification.
    
    This endpoint is protected by signature verification middleware.
    Only valid signed requests from Shopify will reach this handler.
    
    Returns:
        dict: Context information from verified request
    """
    # Signature already verified by middleware
    context = request.state.shopify_context
    
    return {
        "success": True,
        "message": "App proxy signature verified successfully",
        "context": {
            "shop": context.shop,
            "logged_in_customer_id": context.logged_in_customer_id,
            "path_prefix": context.path_prefix,
            "timestamp": context.timestamp,
            "is_guest": context.is_guest(),
            "is_customer": context.is_customer(),
        }
    }


@router.post("/shopify/proxy/api/test")
async def test_app_proxy_post(request: Request):
    """
    Test POST endpoint for Shopify app proxy.
    
    Tests that signature verification works with POST requests.
    
    Returns:
        dict: Context and request body
    """
    context = request.state.shopify_context
    
    try:
        body = await request.json()
    except:
        body = {}
    
    return {
        "success": True,
        "message": "POST request verified",
        "context": {
            "shop": context.shop,
            "logged_in_customer_id": context.logged_in_customer_id,
            "is_guest": context.is_guest(),
        },
        "body": body
    }


@router.get("/shopify/proxy/api/customer-info")
async def get_customer_info(request: Request):
    """
    Example endpoint showing how to use customer context.
    
    Returns different information for guests vs logged-in customers.
    
    Returns:
        dict: Customer-specific information
    """
    context = request.state.shopify_context
    
    if context.is_guest():
        return {
            "success": True,
            "user_type": "guest",
            "shop": context.shop,
            "message": "Guest user - login to see your order history",
            "features": {
                "free_previews": 1,
                "can_save_designs": False,
                "can_view_orders": False
            }
        }
    else:
        return {
            "success": True,
            "user_type": "customer",
            "shop": context.shop,
            "customer_id": context.logged_in_customer_id,
            "message": f"Welcome back, customer {context.logged_in_customer_id}!",
            "features": {
                "free_previews": 3,
                "can_save_designs": True,
                "can_view_orders": True
            }
        }


# ============================================================================
# SHOPIFY STAGED UPLOADS ENDPOINT (BE-05)
# ============================================================================

# Constants for file validation
ALLOWED_MIME_TYPES = ["image/jpeg", "image/png", "image/webp"]
MAX_FILE_SIZE_BYTES = 10 * 1024 * 1024  # 10MB
VALID_ROLES = ["pet_photo", "reference_image"]


@router.post("/shopify/proxy/api/uploads/staged", response_model=StagedUploadResponse)
async def create_staged_upload(request_data: StagedUploadRequest, request: Request):
    """
    Create a Shopify staged upload for file uploads.
    
    This endpoint prepares a secure upload location in Shopify's storage,
    allowing the frontend to upload files directly to Shopify instead of
    going through your backend (saves bandwidth and improves performance).
    
    Security:
    - Requires valid Shopify app proxy signature (BE-03)
    - Validates file type (only jpg, png, webp)
    - Validates file size (max 10MB)
    - Validates role (only specific use cases)
    
    Flow:
    1. Frontend calls this endpoint with file metadata
    2. Backend validates the request
    3. Backend calls Shopify to create staged upload
    4. Backend returns upload URL and parameters
    5. Frontend uploads directly to Shopify using returned credentials
    6. Frontend uses resource_url for portrait generation
    
    Args:
        request_data: File metadata (filename, mime_type, size, role)
        request: FastAPI request (contains Shopify context from BE-03)
        
    Returns:
        StagedUploadResponse: Upload URL, resource URL, and upload parameters
        
    Raises:
        HTTPException 400: Invalid mime type, file size, or role
        HTTPException 500: Shopify API error
    """
    # Get Shopify context (verified by BE-03 middleware)
    context = request.state.shopify_context
    
    # Validate mime type
    if request_data.mime_type not in ALLOWED_MIME_TYPES:
        logger.warning(
            f"Invalid mime type: {request_data.mime_type} from {context.shop}"
        )
        raise HTTPException(
            status_code=400,
            detail=f"Invalid file type. Allowed types: {', '.join(ALLOWED_MIME_TYPES)}"
        )
    
    # Validate file size
    if request_data.size_bytes > MAX_FILE_SIZE_BYTES:
        size_mb = request_data.size_bytes / (1024 * 1024)
        max_mb = MAX_FILE_SIZE_BYTES / (1024 * 1024)
        logger.warning(
            f"File too large: {size_mb:.2f}MB (max: {max_mb}MB) from {context.shop}"
        )
        raise HTTPException(
            status_code=400,
            detail=f"File too large. Maximum size: {max_mb}MB, provided: {size_mb:.2f}MB"
        )
    
    # Validate role
    if request_data.role not in VALID_ROLES:
        logger.warning(
            f"Invalid role: {request_data.role} from {context.shop}"
        )
        raise HTTPException(
            status_code=400,
            detail=f"Invalid role. Allowed roles: {', '.join(VALID_ROLES)}"
        )
    
    # Prepare Shopify staged upload input
    try:
        client = get_graphql_client()
        
        # Build GraphQL input
        staged_upload_input = [{
            "filename": request_data.filename,
            "mimeType": request_data.mime_type,
            "resource": "IMAGE",
            "fileSize": str(request_data.size_bytes)
        }]
        
        # Call Shopify API
        logger.info(
            f"Creating staged upload: {request_data.filename} "
            f"({request_data.size_bytes} bytes, {request_data.mime_type}) "
            f"for {context.shop}"
        )
        
        result = await client.execute(
            shopify_queries.CREATE_STAGED_UPLOAD_MUTATION,
            variables={"input": staged_upload_input},
            operation_name="CreateStagedUpload"
        )
        
        # Check for errors
        user_errors = result.get("stagedUploadsCreate", {}).get("userErrors", [])
        if user_errors:
            error_messages = [f"{err['field']}: {err['message']}" for err in user_errors]
            logger.error(f"Shopify staged upload failed: {', '.join(error_messages)}")
            raise HTTPException(
                status_code=500,
                detail=f"Shopify upload preparation failed: {', '.join(error_messages)}"
            )
        
        # Extract staged targets
        staged_targets = result.get("stagedUploadsCreate", {}).get("stagedTargets", [])
        if not staged_targets or len(staged_targets) == 0:
            logger.error("No staged targets returned from Shopify")
            raise HTTPException(
                status_code=500,
                detail="Failed to create upload target"
            )
        
        # Get first target
        target = staged_targets[0]
        
        # Convert parameters to response format
        parameters = [
            StagedUploadParameter(name=param["name"], value=param["value"])
            for param in target.get("parameters", [])
        ]
        
        logger.info(
            f"✓ Staged upload created: {target['resourceUrl']} for {context.shop}"
        )
        
        return StagedUploadResponse(
            success=True,
            upload_url=target["url"],
            resource_url=target["resourceUrl"],
            parameters=parameters
        )
    
    except HTTPException:
        # Re-raise HTTP exceptions
        raise
    
    except Exception as e:
        logger.error(f"Unexpected error creating staged upload: {e}", exc_info=True)
        raise HTTPException(
            status_code=500,
            detail=f"Failed to create staged upload: {str(e)}"
        )



# ============================================================================
# METAOBJECT SETUP AND TESTING ENDPOINTS (BE-04)
# ============================================================================

@router.post("/shopify/metaobjects/setup")
async def setup_metaobjects():
    """
    Setup all metaobject definitions.
    
    This is idempotent - safe to run multiple times.
    Will skip definitions that already exist.
    
    Returns:
        dict: Setup results
    """
    try:
        results = await metaobject_setup.setup_all_definitions()
        return results
    
    except Exception as e:
        logger.error(f"Setup failed: {e}")
        raise HTTPException(
            status_code=500,
            detail=f"Metaobject setup failed: {str(e)}"
        )


@router.get("/shopify/metaobjects/verify")
async def verify_metaobjects():
    """
    Verify that all required metaobject definitions exist.
    
    Returns:
        dict: Verification results
    """
    try:
        results = await metaobject_setup.verify_definitions()
        
        if not results["success"]:
            return {
                "success": False,
                "message": "Some definitions are missing",
                "missing": results["missing"],
                "found": results["definitions"]
            }
        
        return {
            "success": True,
            "message": "All required definitions exist",
            "definitions": results["definitions"]
        }
    
    except Exception as e:
        logger.error(f"Verification failed: {e}")
        raise HTTPException(
            status_code=500,
            detail=f"Verification failed: {str(e)}"
        )


@router.get("/shopify/metaobjects/list")
async def list_metaobjects():
    """
    List all metaobject definitions in the store.
    
    Returns:
        dict: All metaobject definitions
    """
    try:
        definitions = await metaobject_setup.list_all_definitions()
        
        return {
            "success": True,
            "count": len(definitions),
            "definitions": definitions
        }
    
    except Exception as e:
        logger.error(f"List failed: {e}")
        raise HTTPException(
            status_code=500,
            detail=f"Failed to list definitions: {str(e)}"
        )


@router.post("/shopify/metaobjects/test/create-job")
async def test_create_job():
    """
    Smoke test: Create a test image job metaobject.
    
    Tests that metaobject creation works correctly.
    
    Returns:
        dict: Created job details
    """
    try:
        # Create test job
        test_job = await metaobject_service.create_metaobject(
            metaobject_type=defs.IMAGE_JOB_TYPE,
            fields={
                "job_id": f"test_{int(time.time())}",
                "customer_id": "test_customer_123",
                "is_guest": False,
                "pet_image_url": "https://example.com/pet.jpg",
                "reference_image_url": "https://example.com/reference.jpg",
                "style": "Pop Art",
                "status": "pending",
                "size": "1024x1024",
                "output_format": "webp",
                "created_at": datetime.utcnow().isoformat()
            }
        )
        
        return {
            "success": True,
            "message": "Test job created successfully",
            "job": {
                "id": test_job["id"],
                "handle": test_job["handle"],
                "type": test_job["type"],
                "fields": metaobject_service.parse_metaobject_fields(test_job["fields"])
            }
        }
    
    except Exception as e:
        logger.error(f"Test job creation failed: {e}")
        raise HTTPException(
            status_code=500,
            detail=f"Failed to create test job: {str(e)}"
        )


@router.get("/shopify/metaobjects/test/read-job/{job_id}")
async def test_read_job(job_id: str):
    """
    Smoke test: Read a metaobject by ID.
    
    Args:
        job_id: Metaobject ID (gid://...)
        
    Returns:
        dict: Job details
    """
    try:
        job = await metaobject_service.get_metaobject(job_id)
        
        if not job:
            raise HTTPException(
                status_code=404,
                detail=f"Job not found: {job_id}"
            )
        
        return {
            "success": True,
            "job": {
                "id": job["id"],
                "handle": job["handle"],
                "type": job["type"],
                "fields": metaobject_service.parse_metaobject_fields(job["fields"])
            }
        }
    
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Test job read failed: {e}")
        raise HTTPException(
            status_code=500,
            detail=f"Failed to read test job: {str(e)}"
        )


@router.get("/shopify/metaobjects/test/list-jobs")
async def test_list_jobs():
    """
    Smoke test: List all image job metaobjects.
    
    Returns:
        dict: List of jobs
    """
    try:
        jobs = await metaobject_service.query_metaobjects(
            metaobject_type=defs.IMAGE_JOB_TYPE,
            limit=10
        )
        
        parsed_jobs = []
        for job in jobs:
            parsed_jobs.append({
                "id": job["id"],
                "handle": job["handle"],
                "fields": metaobject_service.parse_metaobject_fields(job["fields"])
            })
        
        return {
            "success": True,
            "count": len(parsed_jobs),
            "jobs": parsed_jobs
        }
    
    except Exception as e:
        logger.error(f"Test job list failed: {e}")
        raise HTTPException(
            status_code=500,
            detail=f"Failed to list test jobs: {str(e)}"
        )


@router.delete("/shopify/metaobjects/test/delete-job/{job_id}")
async def test_delete_job(job_id: str):
    """
    Smoke test: Delete a metaobject.
    
    Args:
        job_id: Metaobject ID (gid://...)
        
    Returns:
        dict: Deletion result
    """
    try:
        await metaobject_service.delete_metaobject(job_id)
        
        return {
            "success": True,
            "message": f"Job deleted: {job_id}"
        }
    
    except Exception as e:
        logger.error(f"Test job deletion failed: {e}")
        raise HTTPException(
            status_code=500,
            detail=f"Failed to delete test job: {str(e)}"
        )
