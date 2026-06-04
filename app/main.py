from fastapi import FastAPI, Request, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from contextlib import asynccontextmanager
from app.api.routes import router
from app.config import settings
from app.services.shopify.auth import verify_app_proxy_signature
import logging
import uuid
import time

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan: startup and shutdown events"""
    # Startup
    logger.info("=" * 60)
    logger.info("SketchAPaw Backend Starting...")
    logger.info(f"Environment: {settings.app_env}")
    logger.info(f"Base URL: {settings.app_base_url}")
    logger.info(f"Debug Mode: {settings.debug}")
    logger.info("-" * 60)
    
    # OpenAI Configuration
    logger.info(f"OpenAI Model: {settings.openai_image_model}")
    logger.info(f"OpenAI API Key: {'*' * 20 + settings.openai_api_key[-4:]}")
    logger.info(f"OpenAI Max Concurrent: {settings.openai_max_concurrent_jobs}")
    logger.info("-" * 60)
    
    # Shopify Configuration
    if settings.is_shopify_configured:
        logger.info(f"Shopify Shop: {settings.shopify_shop_domain}")
        logger.info(f"Shopify API Version: {settings.shopify_api_version}")
        logger.info(f"Shopify Token: {'*' * 20 + settings.shopify_admin_access_token[-4:]}")
        logger.info("Shopify Integration: ENABLED ✓")
    else:
        logger.warning("Shopify Integration: DISABLED (not configured)")
    logger.info("-" * 60)
    
    # Guest Mode
    if settings.is_guest_mode_enabled:
        logger.info(f"Guest Mode: ENABLED ✓")
        logger.info(f"Guest Daily Limit: {settings.max_guest_generations_per_day}")
        logger.info(f"Customer Daily Limit: {settings.max_customer_generations_per_day}")
    else:
        logger.warning("Guest Mode: DISABLED (no secret configured)")
    logger.info("-" * 60)
    
    # Legacy services
    logger.info(f"Cloudinary Cloud: {settings.cloudinary_cloud_name}")
    logger.info(f"Max Image Size: {settings.max_image_size_mb}MB")
    logger.info(f"Allowed Formats: {settings.allowed_image_formats}")
    logger.info(f"CORS Origins: {settings.cors_origins}")
    logger.info("=" * 60)
    
    # Validate production requirements
    if settings.app_env == "production":
        missing = settings.validate_required_for_production()
        if missing:
            logger.error("PRODUCTION MODE: Missing required environment variables:")
            for var in missing:
                logger.error(f"  - {var}")
            raise RuntimeError(f"Missing required environment variables: {', '.join(missing)}")
        logger.info("Production configuration: VALIDATED ✓")
    
    yield
    
    # Shutdown
    logger.info("SketchAPaw Backend Shutting Down...")



# Create FastAPI app with lifespan
app = FastAPI(
    title="SketchAPaw Backend",
    description="AI-powered pet portrait generation service",
    version="1.0.0",
    debug=settings.debug,
    lifespan=lifespan
)

# Configure CORS with explicit origins
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# Shopify App Proxy Signature Verification Middleware
@app.middleware("http")
async def verify_shopify_proxy_middleware(request: Request, call_next):
    """
    Verify Shopify app proxy signatures for all /shopify/proxy/* routes.
    
    This middleware automatically verifies HMAC signatures before route handlers
    are called, ensuring all proxied requests come from Shopify.
    """
    # Only verify routes that start with /shopify/proxy/
    if request.url.path.startswith("/shopify/proxy/"):
        try:
            # Verify signature and extract context
            context = verify_app_proxy_signature(request)
            
            # Store context in request state for route handlers
            request.state.shopify_context = context
            
        except HTTPException as e:
            # Convert HTTPException to JSONResponse for middleware
            return JSONResponse(
                status_code=e.status_code,
                content={"detail": e.detail}
            )
        except Exception as e:
            # Catch any other unexpected errors
            logger.error(f"Unexpected error in signature verification: {e}", exc_info=True)
            return JSONResponse(
                status_code=500,
                content={"detail": "Internal server error during signature verification"}
            )
    
    # Continue to next middleware or route handler
    response = await call_next(request)
    return response


# Request ID middleware
@app.middleware("http")
async def add_request_id_and_logging(request: Request, call_next):
    """Add request ID to all requests and log request/response"""
    request_id = request.headers.get("X-Request-Id", str(uuid.uuid4()))
    request.state.request_id = request_id
    
    start_time = time.time()
    
    # Log request
    logger.info(
        f"Request started",
        extra={
            "request_id": request_id,
            "method": request.method,
            "path": request.url.path,
            "client": request.client.host if request.client else None
        }
    )
    
    response = await call_next(request)
    
    # Add request ID to response headers
    response.headers["X-Request-Id"] = request_id
    
    # Log response
    duration_ms = int((time.time() - start_time) * 1000)
    logger.info(
        f"Request completed",
        extra={
            "request_id": request_id,
            "method": request.method,
            "path": request.url.path,
            "status_code": response.status_code,
            "duration_ms": duration_ms
        }
    )
    
    return response


# Include routes
app.include_router(router)


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "app.main:app",
        host=settings.api_host,
        port=settings.api_port,
        reload=settings.debug
    )
