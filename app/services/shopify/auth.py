"""
Shopify App Proxy Authentication

Verifies HMAC signatures from Shopify app proxy requests.
Protects backend APIs from unauthorized access.
"""

import hmac
import hashlib
import time
import logging
from typing import Dict, Optional
from urllib.parse import parse_qs
from fastapi import HTTPException, Request
from app.config import settings

logger = logging.getLogger(__name__)

# Maximum age for proxied requests (5 minutes)
MAX_PROXY_AGE_SECONDS = 300


class ShopifyProxyContext:
    """
    Context information extracted from verified Shopify app proxy request.
    """
    
    def __init__(
        self,
        shop: str,
        logged_in_customer_id: Optional[str],
        path_prefix: str,
        timestamp: int
    ):
        self.shop = shop
        self.logged_in_customer_id = logged_in_customer_id
        self.path_prefix = path_prefix
        self.timestamp = timestamp
    
    def __repr__(self) -> str:
        return (
            f"ShopifyProxyContext("
            f"shop={self.shop}, "
            f"customer_id={self.logged_in_customer_id or 'guest'}, "
            f"timestamp={self.timestamp})"
        )
    
    def is_guest(self) -> bool:
        """Check if this is a guest request (not logged in)"""
        return not self.logged_in_customer_id
    
    def is_customer(self) -> bool:
        """Check if this is a logged-in customer"""
        return bool(self.logged_in_customer_id)


def verify_app_proxy_signature(request: Request) -> ShopifyProxyContext:
    """
    Verify Shopify app proxy request signature.
    
    Shopify signs all app proxy requests with HMAC-SHA256 using your app secret.
    This function verifies the signature to ensure the request came from Shopify.
    
    Args:
        request: FastAPI Request object
        
    Returns:
        ShopifyProxyContext: Verified request context with shop, customer_id, etc.
        
    Raises:
        HTTPException(401): If signature is missing, invalid, or expired
        
    How Shopify Signing Works:
    1. Shopify takes all query params except 'signature'
    2. Sorts them alphabetically by key
    3. Joins them as "key=value&key=value"
    4. Creates HMAC-SHA256 hash using app secret
    5. Adds the hash as 'signature' parameter
    
    Example signed URL:
    /shopify/proxy/api/test?
      shop=store.myshopify.com
      &logged_in_customer_id=123
      &timestamp=1717405200
      &signature=a1b2c3d4e5f6...
    """
    
    # Check if app secret is configured
    if not settings.shopify_app_secret:
        logger.error("SHOPIFY_APP_SECRET not configured")
        raise HTTPException(
            status_code=500,
            detail="Shopify app secret not configured"
        )
    
    # Parse query string
    raw_query = request.url.query
    if not raw_query:
        logger.warning("App proxy request missing query parameters")
        raise HTTPException(
            status_code=401,
            detail="Missing Shopify signature parameters"
        )
    
    # Parse query parameters (keep blank values for signature verification)
    parsed = parse_qs(raw_query, keep_blank_values=True)
    
    # Extract signature
    signature_values = parsed.pop("signature", None)
    if not signature_values:
        logger.warning(f"App proxy request missing signature: {request.url.path}")
        raise HTTPException(
            status_code=401,
            detail="Missing Shopify signature"
        )
    
    received_signature = signature_values[0]
    
    # Build message string for HMAC verification
    # Shopify sorts parameters alphabetically and joins as key=value
    message_parts = []
    for key in sorted(parsed.keys()):
        values = parsed[key]
        # Join multiple values with comma (though Shopify typically sends single values)
        value = ",".join(values)
        message_parts.append(f"{key}={value}")
    
    message = "&".join(message_parts)
    
    # Calculate expected signature
    expected_signature = hmac.new(
        settings.shopify_app_secret.encode("utf-8"),
        message.encode("utf-8"),
        hashlib.sha256
    ).hexdigest()
    
    # Compare signatures (constant-time comparison to prevent timing attacks)
    if not hmac.compare_digest(expected_signature, received_signature):
        logger.warning(
            f"Invalid Shopify signature: path={request.url.path}, "
            f"shop={parsed.get('shop', ['unknown'])[0]}"
        )
        raise HTTPException(
            status_code=401,
            detail="Invalid Shopify signature"
        )
    
    # Signature is valid! Now validate timestamp freshness
    timestamp_str = parsed.get("timestamp", ["0"])[0] or "0"
    try:
        request_timestamp = int(timestamp_str)
    except ValueError:
        logger.warning(f"Invalid timestamp format: {timestamp_str}")
        raise HTTPException(
            status_code=401,
            detail="Invalid timestamp format"
        )
    
    current_timestamp = int(time.time())
    age = abs(current_timestamp - request_timestamp)
    
    if age > MAX_PROXY_AGE_SECONDS:
        logger.warning(
            f"Expired app proxy request: age={age}s, "
            f"max={MAX_PROXY_AGE_SECONDS}s, "
            f"path={request.url.path}"
        )
        raise HTTPException(
            status_code=401,
            detail=f"Request expired (age: {age}s, max: {MAX_PROXY_AGE_SECONDS}s)"
        )
    
    # Extract context information
    shop = parsed.get("shop", [None])[0]
    if not shop:
        logger.warning("App proxy request missing 'shop' parameter")
        raise HTTPException(
            status_code=401,
            detail="Missing shop parameter"
        )
    
    # logged_in_customer_id can be empty string for guest users
    customer_id_value = parsed.get("logged_in_customer_id", [""])[0]
    logged_in_customer_id = customer_id_value if customer_id_value else None
    
    path_prefix = parsed.get("path_prefix", [""])[0] or ""
    
    # Create context
    context = ShopifyProxyContext(
        shop=shop,
        logged_in_customer_id=logged_in_customer_id,
        path_prefix=path_prefix,
        timestamp=request_timestamp
    )
    
    # Log successful verification
    customer_type = "customer" if context.is_customer() else "guest"
    logger.info(
        f"✓ Verified app proxy request: "
        f"shop={shop}, "
        f"type={customer_type}, "
        f"customer_id={logged_in_customer_id or 'none'}, "
        f"path={request.url.path}"
    )
    
    return context


def create_test_signature(
    params: Dict[str, str],
    app_secret: Optional[str] = None
) -> str:
    """
    Create a test signature for app proxy requests.
    
    Useful for testing and development.
    
    Args:
        params: Query parameters (without signature)
        app_secret: Optional app secret (uses configured secret if not provided)
        
    Returns:
        str: HMAC-SHA256 signature
        
    Example:
        params = {
            "shop": "test.myshopify.com",
            "timestamp": str(int(time.time())),
            "logged_in_customer_id": "123"
        }
        signature = create_test_signature(params)
        # Use signature in test request
    """
    secret = app_secret or settings.shopify_app_secret
    
    # Sort and join
    message = "&".join(
        f"{key}={value}"
        for key, value in sorted(params.items())
    )
    
    # Create HMAC
    signature = hmac.new(
        secret.encode("utf-8"),
        message.encode("utf-8"),
        hashlib.sha256
    ).hexdigest()
    
    return signature


def require_shopify_proxy(request: Request) -> ShopifyProxyContext:
    """
    Dependency function to require Shopify app proxy authentication.
    
    Use this in route handlers to ensure request is from Shopify:
    
    @router.get("/shopify/proxy/api/endpoint")
    async def endpoint(context: ShopifyProxyContext = Depends(require_shopify_proxy)):
        shop = context.shop
        customer_id = context.logged_in_customer_id
        ...
    
    Args:
        request: FastAPI Request object
        
    Returns:
        ShopifyProxyContext: Verified request context
        
    Raises:
        HTTPException(401): If verification fails
    """
    return verify_app_proxy_signature(request)
