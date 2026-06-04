"""
Unit tests for ShopifyTokenManager

Tests token caching, expiry, and error handling.
"""

import pytest
import time
from unittest.mock import AsyncMock, patch, MagicMock
from app.services.shopify.token_manager import ShopifyTokenManager


@pytest.fixture
def token_manager():
    """Create a fresh token manager for each test"""
    return ShopifyTokenManager()


@pytest.fixture
def mock_httpx_response():
    """Mock successful token response"""
    response = MagicMock()
    response.status_code = 200
    response.json.return_value = {
        "access_token": "shpat_test_token_12345",
        "scope": "write_customers,write_files",
        "expires_in": 86400,
    }
    return response


class TestTokenCaching:
    """Test token caching behavior"""
    
    @pytest.mark.asyncio
    async def test_token_cached_on_second_call(self, token_manager, mock_httpx_response):
        """Token should be cached and not regenerated on second call"""
        with patch("httpx.AsyncClient") as mock_client:
            mock_client.return_value.__aenter__.return_value.post = AsyncMock(
                return_value=mock_httpx_response
            )
            
            # First call - should fetch token
            token1 = await token_manager.get_token()
            
            # Second call - should use cached token
            token2 = await token_manager.get_token()
            
            # Should be the same token
            assert token1 == token2
            assert token1 == "shpat_test_token_12345"
            
            # HTTP client should only be called once
            assert mock_client.return_value.__aenter__.return_value.post.call_count == 1
    
    @pytest.mark.asyncio
    async def test_token_info_shows_cached_status(self, token_manager, mock_httpx_response):
        """Token info should reflect cached token status"""
        with patch("httpx.AsyncClient") as mock_client:
            mock_client.return_value.__aenter__.return_value.post = AsyncMock(
                return_value=mock_httpx_response
            )
            
            # Before getting token
            info_before = token_manager.get_token_info()
            assert info_before["has_token"] is False
            
            # After getting token
            await token_manager.get_token()
            info_after = token_manager.get_token_info()
            assert info_after["has_token"] is True
            assert info_after["is_expired"] is False
            # Check that token is masked (should contain asterisks and last 4 chars)
            assert "*" in info_after["masked_token"]
            assert "2345" in info_after["masked_token"]  # Last 4 of test token


class TestTokenExpiry:
    """Test token expiry and refresh behavior"""
    
    @pytest.mark.asyncio
    async def test_expired_token_refreshed(self, token_manager, mock_httpx_response):
        """Expired token should be automatically refreshed"""
        with patch("httpx.AsyncClient") as mock_client:
            mock_client.return_value.__aenter__.return_value.post = AsyncMock(
                return_value=mock_httpx_response
            )
            
            # Get initial token
            token1 = await token_manager.get_token()
            
            # Manually expire the token
            token_manager._expires_at = time.time() - 1
            
            # Next call should refresh
            token2 = await token_manager.get_token()
            
            # Should have made 2 HTTP calls
            assert mock_client.return_value.__aenter__.return_value.post.call_count == 2
    
    @pytest.mark.asyncio
    async def test_token_refresh_before_buffer_expires(self, token_manager, mock_httpx_response):
        """Token should refresh before it actually expires (buffer time)"""
        with patch("httpx.AsyncClient") as mock_client:
            mock_client.return_value.__aenter__.return_value.post = AsyncMock(
                return_value=mock_httpx_response
            )
            
            # Get token
            await token_manager.get_token()
            
            # Set expiry within buffer window (< 5 minutes)
            token_manager._expires_at = time.time() + 200  # 200 seconds = ~3 minutes
            
            # Should be considered expired due to buffer
            assert token_manager._is_expired() is True
            
            # Next call should refresh
            await token_manager.get_token()
            
            assert mock_client.return_value.__aenter__.return_value.post.call_count == 2


class TestErrorHandling:
    """Test error handling scenarios"""
    
    @pytest.mark.asyncio
    async def test_http_error_raises_runtime_error(self, token_manager):
        """HTTP errors should raise RuntimeError"""
        mock_response = MagicMock()
        mock_response.status_code = 401
        mock_response.text = "Unauthorized"
        mock_response.raise_for_status.side_effect = Exception("HTTP 401")
        
        with patch("httpx.AsyncClient") as mock_client:
            mock_client.return_value.__aenter__.return_value.post = AsyncMock(
                return_value=mock_response
            )
            
            with pytest.raises(RuntimeError, match="Token refresh failed"):
                await token_manager.get_token()
    
    @pytest.mark.asyncio
    async def test_missing_access_token_raises_error(self, token_manager):
        """Missing access_token in response should raise error"""
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "scope": "write_customers",
            "expires_in": 86400,
            # No access_token!
        }
        
        with patch("httpx.AsyncClient") as mock_client:
            mock_client.return_value.__aenter__.return_value.post = AsyncMock(
                return_value=mock_response
            )
            
            with pytest.raises(RuntimeError, match="No access_token"):
                await token_manager.get_token()
    
    @pytest.mark.asyncio
    async def test_network_error_raises_runtime_error(self, token_manager):
        """Network errors should raise RuntimeError"""
        with patch("httpx.AsyncClient") as mock_client:
            mock_client.return_value.__aenter__.return_value.post = AsyncMock(
                side_effect=Exception("Network error")
            )
            
            with pytest.raises(RuntimeError, match="Token refresh failed"):
                await token_manager.get_token()


class TestForceRefresh:
    """Test force refresh functionality"""
    
    @pytest.mark.asyncio
    async def test_force_refresh_ignores_cache(self, token_manager, mock_httpx_response):
        """Force refresh should always get new token"""
        with patch("httpx.AsyncClient") as mock_client:
            mock_client.return_value.__aenter__.return_value.post = AsyncMock(
                return_value=mock_httpx_response
            )
            
            # Get token normally
            token1 = await token_manager.get_token()
            
            # Force refresh
            token2 = await token_manager.force_refresh()
            
            # Should have made 2 HTTP calls
            assert mock_client.return_value.__aenter__.return_value.post.call_count == 2
