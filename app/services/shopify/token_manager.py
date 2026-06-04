"""
Shopify Admin API Token Manager

Handles automatic token refresh using client credentials OAuth flow.
Caches tokens in memory and refreshes before expiry.
"""

import asyncio
import time
import logging
from typing import Optional
import httpx
from app.config import settings

logger = logging.getLogger(__name__)


class ShopifyTokenManager:
    """
    Manages Shopify Admin API access tokens with automatic refresh.
    
    Features:
    - Caches token in memory
    - Automatically refreshes before expiry
    - Thread-safe with asyncio lock
    - Never returns None (raises error if can't get token)
    """
    
    def __init__(self):
        """Initialize token manager with empty cache"""
        self._token: Optional[str] = None
        self._expires_at: float = 0
        self._lock = asyncio.Lock()
        self._refresh_buffer_seconds = 300  # Refresh 5 minutes before expiry
        
        logger.info("ShopifyTokenManager initialized")
    
    async def get_token(self) -> str:
        """
        Get a valid access token, refreshing if necessary.
        
        Returns:
            str: Valid Shopify Admin API access token
            
        Raises:
            RuntimeError: If token cannot be obtained
        """
        async with self._lock:
            # If we already have a valid token that's not about to expire, return it
            if self._token and not self._is_expired():
                logger.debug("Using cached token")
                return self._token
            
            # Token is expired or about to expire, refresh it
            logger.info("Token expired or missing, refreshing...")
            await self._refresh_token()
            
            return self._token
    
    def _is_expired(self) -> bool:
        """
        Check if the current token is expired or about to expire.
        
        Returns:
            bool: True if token should be refreshed
        """
        if not self._token or self._expires_at == 0:
            return True
        
        # Consider token expired if it expires within the buffer time
        time_until_expiry = self._expires_at - time.time()
        return time_until_expiry < self._refresh_buffer_seconds
    
    async def _refresh_token(self) -> None:
        """
        Refresh the access token using client credentials OAuth flow.
        
        Raises:
            RuntimeError: If token refresh fails
        """
        if not settings.shopify_shop_domain:
            raise RuntimeError("SHOPIFY_SHOP_DOMAIN not configured")
        
        if not settings.shopify_client_id or not settings.shopify_client_secret:
            raise RuntimeError("Shopify client credentials not configured")
        
        url = f"https://{settings.shopify_shop_domain}/admin/oauth/access_token"
        
        data = {
            "grant_type": "client_credentials",
            "client_id": settings.shopify_client_id,
            "client_secret": settings.shopify_client_secret,
        }
        
        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                logger.info(f"Requesting new access token from {settings.shopify_shop_domain}")
                
                response = await client.post(
                    url,
                    headers={"Content-Type": "application/x-www-form-urlencoded"},
                    data=data,
                )
                
                response.raise_for_status()
                result = response.json()
            
            # Extract token and expiry
            self._token = result.get("access_token")
            expires_in = result.get("expires_in", 86400)  # Default 24 hours
            scope = result.get("scope", "")
            
            if not self._token:
                raise RuntimeError("No access_token in response")
            
            # Calculate expiry time
            self._expires_at = time.time() + expires_in
            
            # Log success (mask token)
            masked_token = "*" * 20 + self._token[-4:] if len(self._token) > 4 else "****"
            logger.info(
                f"✅ Token refresh successful: {masked_token}, "
                f"expires in {expires_in}s ({expires_in // 3600}h), "
                f"scopes: {scope}"
            )
        
        except httpx.HTTPStatusError as e:
            logger.error(f"HTTP error during token refresh: {e.response.status_code} - {e.response.text}")
            raise RuntimeError(f"Token refresh failed: {e.response.status_code}") from e
        
        except httpx.RequestError as e:
            logger.error(f"Network error during token refresh: {e}")
            raise RuntimeError("Token refresh failed: network error") from e
        
        except Exception as e:
            logger.error(f"Unexpected error during token refresh: {e}")
            raise RuntimeError(f"Token refresh failed: {e}") from e
    
    async def force_refresh(self) -> str:
        """
        Force a token refresh regardless of expiry status.
        
        Useful for testing or recovery from token issues.
        
        Returns:
            str: New access token
        """
        async with self._lock:
            logger.info("Forcing token refresh")
            self._token = None
            self._expires_at = 0
            await self._refresh_token()
            return self._token
    
    def get_token_info(self) -> dict:
        """
        Get information about the current token (for debugging/monitoring).
        
        Returns:
            dict: Token status information
        """
        if not self._token:
            return {
                "has_token": False,
                "is_expired": True,
                "expires_in_seconds": 0,
            }
        
        time_until_expiry = max(0, self._expires_at - time.time())
        
        return {
            "has_token": True,
            "is_expired": self._is_expired(),
            "expires_in_seconds": int(time_until_expiry),
            "expires_in_hours": round(time_until_expiry / 3600, 2),
            "masked_token": "*" * 20 + self._token[-4:] if len(self._token) > 4 else "****",
        }


# Global singleton instance
_token_manager: Optional[ShopifyTokenManager] = None


def get_token_manager() -> ShopifyTokenManager:
    """
    Get the global ShopifyTokenManager singleton instance.
    
    Returns:
        ShopifyTokenManager: Global token manager instance
    """
    global _token_manager
    
    if _token_manager is None:
        _token_manager = ShopifyTokenManager()
    
    return _token_manager
