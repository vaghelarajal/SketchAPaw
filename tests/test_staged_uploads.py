"""
Unit tests for Shopify Staged Uploads (BE-05)

Tests file upload validation and Shopify staged upload creation.
"""

import pytest
import time
import hmac
import hashlib
from unittest.mock import MagicMock, AsyncMock, patch
from fastapi import HTTPException
from fastapi.testclient import TestClient


def create_signed_request_params(app_secret: str = "test_secret") -> dict:
    """Helper to create valid signed request parameters"""
    params = {
        "shop": "test.myshopify.com",
        "timestamp": str(int(time.time())),
        "path_prefix": "/apps/sketchapaw",
        "logged_in_customer_id": "123456"
    }
    
    message = "&".join(f"{k}={v}" for k, v in sorted(params.items()))
    signature = hmac.new(
        app_secret.encode("utf-8"),
        message.encode("utf-8"),
        hashlib.sha256
    ).hexdigest()
    
    params["signature"] = signature
    return params


class TestValidRequests:
    """Test valid staged upload requests"""
    
    @patch("app.api.routes.get_graphql_client")
    @patch("app.services.shopify.auth.settings.shopify_app_secret", "test_secret")
    def test_valid_jpeg_upload(self, mock_get_client):
        """Valid JPEG upload should return upload URL and parameters"""
        from app.main import app
        
        # Mock GraphQL response
        mock_client = AsyncMock()
        mock_client.execute = AsyncMock(return_value={
            "stagedUploadsCreate": {
                "stagedTargets": [{
                    "url": "https://upload.shopify.com/test",
                    "resourceUrl": "https://cdn.shopify.com/files/test.jpg",
                    "parameters": [
                        {"name": "key", "value": "uploads/test.jpg"},
                        {"name": "policy", "value": "policy123"},
                        {"name": "signature", "value": "sig123"}
                    ]
                }],
                "userErrors": []
            }
        })
        mock_get_client.return_value = mock_client
        
        client = TestClient(app)
        
        # Create signed request
        params = create_signed_request_params()
        query_string = "&".join(f"{k}={v}" for k, v in params.items())
        
        response = client.post(
            f"/shopify/proxy/api/uploads/staged?{query_string}",
            json={
                "filename": "my-dog.jpg",
                "mime_type": "image/jpeg",
                "size_bytes": 524288,
                "role": "pet_photo"
            }
        )
        
        assert response.status_code == 200
        data = response.json()
        assert data["success"] is True
        assert data["upload_url"] == "https://upload.shopify.com/test"
        assert data["resource_url"] == "https://cdn.shopify.com/files/test.jpg"
        assert len(data["parameters"]) == 3
    
    @patch("app.api.routes.get_graphql_client")
    @patch("app.services.shopify.auth.settings.shopify_app_secret", "test_secret")
    def test_valid_png_upload(self, mock_get_client):
        """Valid PNG upload should succeed"""
        from app.main import app
        
        mock_client = AsyncMock()
        mock_client.execute = AsyncMock(return_value={
            "stagedUploadsCreate": {
                "stagedTargets": [{
                    "url": "https://upload.shopify.com/test",
                    "resourceUrl": "https://cdn.shopify.com/files/test.png",
                    "parameters": []
                }],
                "userErrors": []
            }
        })
        mock_get_client.return_value = mock_client
        
        client = TestClient(app)
        params = create_signed_request_params()
        query_string = "&".join(f"{k}={v}" for k, v in params.items())
        
        response = client.post(
            f"/shopify/proxy/api/uploads/staged?{query_string}",
            json={
                "filename": "test.png",
                "mime_type": "image/png",
                "size_bytes": 1024000,
                "role": "reference_image"
            }
        )
        
        assert response.status_code == 200
        assert response.json()["success"] is True
    
    @patch("app.api.routes.get_graphql_client")
    @patch("app.services.shopify.auth.settings.shopify_app_secret", "test_secret")
    def test_valid_webp_upload(self, mock_get_client):
        """Valid WEBP upload should succeed"""
        from app.main import app
        
        mock_client = AsyncMock()
        mock_client.execute = AsyncMock(return_value={
            "stagedUploadsCreate": {
                "stagedTargets": [{
                    "url": "https://upload.shopify.com/test",
                    "resourceUrl": "https://cdn.shopify.com/files/test.webp",
                    "parameters": []
                }],
                "userErrors": []
            }
        })
        mock_get_client.return_value = mock_client
        
        client = TestClient(app)
        params = create_signed_request_params()
        query_string = "&".join(f"{k}={v}" for k, v in params.items())
        
        response = client.post(
            f"/shopify/proxy/api/uploads/staged?{query_string}",
            json={
                "filename": "test.webp",
                "mime_type": "image/webp",
                "size_bytes": 800000,
                "role": "pet_photo"
            }
        )
        
        assert response.status_code == 200
        assert response.json()["success"] is True


class TestInvalidMimeType:
    """Test invalid MIME type handling"""
    
    @patch("app.services.shopify.auth.settings.shopify_app_secret", "test_secret")
    def test_pdf_rejected(self):
        """PDF uploads should be rejected"""
        from app.main import app
        
        client = TestClient(app)
        params = create_signed_request_params()
        query_string = "&".join(f"{k}={v}" for k, v in params.items())
        
        response = client.post(
            f"/shopify/proxy/api/uploads/staged?{query_string}",
            json={
                "filename": "document.pdf",
                "mime_type": "application/pdf",
                "size_bytes": 100000,
                "role": "pet_photo"
            }
        )
        
        assert response.status_code == 400
        assert "Invalid file type" in response.json()["detail"]
    
    @patch("app.services.shopify.auth.settings.shopify_app_secret", "test_secret")
    def test_gif_rejected(self):
        """GIF uploads should be rejected"""
        from app.main import app
        
        client = TestClient(app)
        params = create_signed_request_params()
        query_string = "&".join(f"{k}={v}" for k, v in params.items())
        
        response = client.post(
            f"/shopify/proxy/api/uploads/staged?{query_string}",
            json={
                "filename": "animation.gif",
                "mime_type": "image/gif",
                "size_bytes": 200000,
                "role": "pet_photo"
            }
        )
        
        assert response.status_code == 400
        assert "Invalid file type" in response.json()["detail"]


class TestInvalidFileSize:
    """Test file size validation"""
    
    @patch("app.services.shopify.auth.settings.shopify_app_secret", "test_secret")
    def test_oversized_file_rejected(self):
        """Files larger than 10MB should be rejected"""
        from app.main import app
        
        client = TestClient(app)
        params = create_signed_request_params()
        query_string = "&".join(f"{k}={v}" for k, v in params.items())
        
        # 15MB file
        response = client.post(
            f"/shopify/proxy/api/uploads/staged?{query_string}",
            json={
                "filename": "huge-image.jpg",
                "mime_type": "image/jpeg",
                "size_bytes": 15 * 1024 * 1024,
                "role": "pet_photo"
            }
        )
        
        assert response.status_code == 400
        assert "File too large" in response.json()["detail"]
    
    @patch("app.services.shopify.auth.settings.shopify_app_secret", "test_secret")
    def test_exactly_max_size_accepted(self):
        """Files exactly at max size should be accepted"""
        from app.main import app
        
        client = TestClient(app)
        params = create_signed_request_params()
        query_string = "&".join(f"{k}={v}" for k, v in params.items())
        
        # This will fail at GraphQL call but should pass validation
        response = client.post(
            f"/shopify/proxy/api/uploads/staged?{query_string}",
            json={
                "filename": "max-size.jpg",
                "mime_type": "image/jpeg",
                "size_bytes": 10 * 1024 * 1024,  # Exactly 10MB
                "role": "pet_photo"
            }
        )
        
        # Should not be rejected for size (will fail at GraphQL if not mocked)
        assert response.status_code != 400 or "File too large" not in response.json().get("detail", "")


class TestInvalidRole:
    """Test role validation"""
    
    @patch("app.services.shopify.auth.settings.shopify_app_secret", "test_secret")
    def test_invalid_role_rejected(self):
        """Invalid roles should be rejected"""
        from app.main import app
        
        client = TestClient(app)
        params = create_signed_request_params()
        query_string = "&".join(f"{k}={v}" for k, v in params.items())
        
        response = client.post(
            f"/shopify/proxy/api/uploads/staged?{query_string}",
            json={
                "filename": "test.jpg",
                "mime_type": "image/jpeg",
                "size_bytes": 100000,
                "role": "invalid_role"
            }
        )
        
        assert response.status_code == 400
        assert "Invalid role" in response.json()["detail"]


class TestSignatureRequired:
    """Test that signature verification is enforced"""
    
    def test_missing_signature_rejected(self):
        """Requests without signature should be rejected"""
        from app.main import app
        
        client = TestClient(app)
        
        # No signature in query string
        response = client.post(
            "/shopify/proxy/api/uploads/staged",
            json={
                "filename": "test.jpg",
                "mime_type": "image/jpeg",
                "size_bytes": 100000,
                "role": "pet_photo"
            }
        )
        
        assert response.status_code == 401
    
    @patch("app.services.shopify.auth.settings.shopify_app_secret", "test_secret")
    def test_invalid_signature_rejected(self):
        """Requests with invalid signature should be rejected"""
        from app.main import app
        
        client = TestClient(app)
        
        # Invalid signature
        response = client.post(
            "/shopify/proxy/api/uploads/staged?shop=test.myshopify.com&signature=invalid",
            json={
                "filename": "test.jpg",
                "mime_type": "image/jpeg",
                "size_bytes": 100000,
                "role": "pet_photo"
            }
        )
        
        assert response.status_code == 401
