"""
Unit tests for Shopify App Proxy Signature Verification

Tests all signature verification scenarios as per BE-03 acceptance criteria.
"""

import pytest
import time
import hmac
import hashlib
from unittest.mock import MagicMock
from fastapi import HTTPException
from app.services.shopify.auth import (
    verify_app_proxy_signature,
    create_test_signature,
    ShopifyProxyContext,
)


def create_signed_request(
    params: dict,
    app_secret: str = "test_secret",
    include_signature: bool = True
) -> MagicMock:
    """Helper to create a mock request with Shopify signature"""
    
    # Create signature
    if include_signature:
        message = "&".join(
            f"{key}={value}"
            for key, value in sorted(params.items())
        )
        signature = hmac.new(
            app_secret.encode("utf-8"),
            message.encode("utf-8"),
            hashlib.sha256
        ).hexdigest()
        
        # Build query string
        query_parts = [f"{k}={v}" for k, v in params.items()]
        query_parts.append(f"signature={signature}")
        query_string = "&".join(query_parts)
    else:
        # No signature
        query_string = "&".join(f"{k}={v}" for k, v in params.items())
    
    # Create mock request
    request = MagicMock()
    request.url.query = query_string
    request.url.path = "/shopify/proxy/api/test"
    
    return request


class TestMissingSignature:
    """Test: Missing signature returns 401"""
    
    def test_missing_signature_raises_401(self, monkeypatch):
        """Request without signature should raise 401"""
        monkeypatch.setattr("app.services.shopify.auth.settings.shopify_app_secret", "test_secret")
        
        params = {
            "shop": "test.myshopify.com",
            "timestamp": str(int(time.time())),
        }
        
        request = create_signed_request(params, include_signature=False)
        
        with pytest.raises(HTTPException) as exc_info:
            verify_app_proxy_signature(request)
        
        assert exc_info.value.status_code == 401
        assert "Missing Shopify signature" in exc_info.value.detail
    
    def test_empty_query_string_raises_401(self, monkeypatch):
        """Request with no query parameters should raise 401"""
        monkeypatch.setattr("app.services.shopify.auth.settings.shopify_app_secret", "test_secret")
        
        request = MagicMock()
        request.url.query = ""
        request.url.path = "/shopify/proxy/api/test"
        
        with pytest.raises(HTTPException) as exc_info:
            verify_app_proxy_signature(request)
        
        assert exc_info.value.status_code == 401


class TestInvalidSignature:
    """Test: Invalid signature returns 401"""
    
    def test_wrong_signature_raises_401(self, monkeypatch):
        """Request with incorrect signature should raise 401"""
        monkeypatch.setattr("app.services.shopify.auth.settings.shopify_app_secret", "test_secret")
        
        params = {
            "shop": "test.myshopify.com",
            "timestamp": str(int(time.time())),
        }
        
        # Create request with valid signature
        request = create_signed_request(params, app_secret="test_secret")
        
        # Replace signature with wrong one
        request.url.query = request.url.query.replace(
            "signature=",
            "signature=wrong_"
        )
        
        with pytest.raises(HTTPException) as exc_info:
            verify_app_proxy_signature(request)
        
        assert exc_info.value.status_code == 401
        assert "Invalid Shopify signature" in exc_info.value.detail
    
    def test_tampered_parameters_raises_401(self, monkeypatch):
        """Request with tampered parameters should fail signature check"""
        monkeypatch.setattr("app.services.shopify.auth.settings.shopify_app_secret", "test_secret")
        
        params = {
            "shop": "test.myshopify.com",
            "timestamp": str(int(time.time())),
        }
        
        request = create_signed_request(params, app_secret="test_secret")
        
        # Tamper with shop parameter (but keep signature)
        request.url.query = request.url.query.replace(
            "shop=test.myshopify.com",
            "shop=hacker.myshopify.com"
        )
        
        with pytest.raises(HTTPException) as exc_info:
            verify_app_proxy_signature(request)
        
        assert exc_info.value.status_code == 401


class TestExpiredTimestamp:
    """Test: Expired timestamp returns 401"""
    
    def test_old_timestamp_raises_401(self, monkeypatch):
        """Request with timestamp >5 minutes old should raise 401"""
        monkeypatch.setattr("app.services.shopify.auth.settings.shopify_app_secret", "test_secret")
        
        # Timestamp from 10 minutes ago
        old_timestamp = int(time.time()) - 600
        
        params = {
            "shop": "test.myshopify.com",
            "timestamp": str(old_timestamp),
        }
        
        request = create_signed_request(params, app_secret="test_secret")
        
        with pytest.raises(HTTPException) as exc_info:
            verify_app_proxy_signature(request)
        
        assert exc_info.value.status_code == 401
        assert "expired" in exc_info.value.detail.lower()
    
    def test_future_timestamp_raises_401(self, monkeypatch):
        """Request with timestamp in future should raise 401"""
        monkeypatch.setattr("app.services.shopify.auth.settings.shopify_app_secret", "test_secret")
        
        # Timestamp 10 minutes in the future
        future_timestamp = int(time.time()) + 600
        
        params = {
            "shop": "test.myshopify.com",
            "timestamp": str(future_timestamp),
        }
        
        request = create_signed_request(params, app_secret="test_secret")
        
        with pytest.raises(HTTPException) as exc_info:
            verify_app_proxy_signature(request)
        
        assert exc_info.value.status_code == 401


class TestValidRequest:
    """Test: Valid signed request reaches route handler"""
    
    def test_valid_signature_succeeds(self, monkeypatch):
        """Valid signed request should return context"""
        monkeypatch.setattr("app.services.shopify.auth.settings.shopify_app_secret", "test_secret")
        
        params = {
            "shop": "test.myshopify.com",
            "timestamp": str(int(time.time())),
            "path_prefix": "/apps",
            "logged_in_customer_id": "123456789",
        }
        
        request = create_signed_request(params, app_secret="test_secret")
        
        # Should not raise exception
        context = verify_app_proxy_signature(request)
        
        assert isinstance(context, ShopifyProxyContext)
        assert context.shop == "test.myshopify.com"
        assert context.logged_in_customer_id == "123456789"
        assert context.path_prefix == "/apps"
        assert context.is_customer() is True
        assert context.is_guest() is False
    
    def test_guest_request_succeeds(self, monkeypatch):
        """Valid request without customer_id (guest) should succeed"""
        monkeypatch.setattr("app.services.shopify.auth.settings.shopify_app_secret", "test_secret")
        
        params = {
            "shop": "test.myshopify.com",
            "timestamp": str(int(time.time())),
            "path_prefix": "/apps",
            "logged_in_customer_id": "",  # Empty = guest
        }
        
        request = create_signed_request(params, app_secret="test_secret")
        
        context = verify_app_proxy_signature(request)
        
        assert context.logged_in_customer_id is None
        assert context.is_guest() is True
        assert context.is_customer() is False
    
    def test_timestamp_within_5_minutes_succeeds(self, monkeypatch):
        """Request with timestamp within 5 minutes should succeed"""
        monkeypatch.setattr("app.services.shopify.auth.settings.shopify_app_secret", "test_secret")
        
        # Timestamp 4 minutes ago (within limit)
        recent_timestamp = int(time.time()) - 240
        
        params = {
            "shop": "test.myshopify.com",
            "timestamp": str(recent_timestamp),
        }
        
        request = create_signed_request(params, app_secret="test_secret")
        
        context = verify_app_proxy_signature(request)
        
        assert context.shop == "test.myshopify.com"


class TestParameterExtraction:
    """Test: Correct extraction of context parameters"""
    
    def test_all_parameters_extracted(self, monkeypatch):
        """All Shopify parameters should be extracted correctly"""
        monkeypatch.setattr("app.services.shopify.auth.settings.shopify_app_secret", "test_secret")
        
        params = {
            "shop": "mystore.myshopify.com",
            "timestamp": str(int(time.time())),
            "path_prefix": "/apps",
            "logged_in_customer_id": "987654321",
        }
        
        request = create_signed_request(params, app_secret="test_secret")
        
        context = verify_app_proxy_signature(request)
        
        assert context.shop == "mystore.myshopify.com"
        assert context.logged_in_customer_id == "987654321"
        assert context.path_prefix == "/apps"
        assert isinstance(context.timestamp, int)


class TestHelperFunctions:
    """Test helper functions"""
    
    def test_create_test_signature(self, monkeypatch):
        """create_test_signature should generate valid signatures"""
        monkeypatch.setattr("app.services.shopify.auth.settings.shopify_app_secret", "test_secret")
        
        params = {
            "shop": "test.myshopify.com",
            "timestamp": str(int(time.time())),
        }
        
        signature = create_test_signature(params, app_secret="test_secret")
        
        # Signature should be 64 character hex string
        assert len(signature) == 64
        assert all(c in "0123456789abcdef" for c in signature)
    
    def test_context_repr(self, monkeypatch):
        """ShopifyProxyContext repr should be informative"""
        context = ShopifyProxyContext(
            shop="test.myshopify.com",
            logged_in_customer_id="123",
            path_prefix="/apps",
            timestamp=1234567890
        )
        
        repr_str = repr(context)
        
        assert "test.myshopify.com" in repr_str
        assert "123" in repr_str
        assert "1234567890" in repr_str
