"""
Unit tests for ShopifyGraphQLClient

Tests GraphQL execution, rate limiting, and retry logic.
"""

import pytest
from unittest.mock import AsyncMock, patch, MagicMock
from app.services.shopify.graphql_client import (
    ShopifyGraphQLClient,
    ShopifyGraphQLError,
    ShopifyRateLimitError
)


@pytest.fixture
def graphql_client():
    """Create a fresh GraphQL client for each test"""
    return ShopifyGraphQLClient()


@pytest.fixture
def mock_successful_response():
    """Mock successful GraphQL response"""
    return {
        "data": {
            "shop": {
                "name": "Test Shop"
            }
        },
        "extensions": {
            "cost": {
                "requestedQueryCost": 5,
                "actualQueryCost": 5,
                "throttleStatus": {
                    "maximumAvailable": 1000,
                    "currentlyAvailable": 950,
                    "restoreRate": 50
                }
            }
        }
    }


class TestQueryExecution:
    """Test basic query execution"""
    
    @pytest.mark.asyncio
    async def test_successful_query_returns_data(self, graphql_client, mock_successful_response):
        """Successful query should return data"""
        with patch("httpx.AsyncClient") as mock_client:
            mock_response = MagicMock()
            mock_response.status_code = 200
            mock_response.json.return_value = mock_successful_response
            mock_response.raise_for_status = MagicMock()
            
            mock_client.return_value.__aenter__.return_value.post = AsyncMock(
                return_value=mock_response
            )
            
            with patch.object(graphql_client._token_manager, 'get_token', return_value="test_token"):
                result = await graphql_client.execute("query { shop { name } }")
            
            assert result == {"shop": {"name": "Test Shop"}}
    
    @pytest.mark.asyncio
    async def test_query_with_variables(self, graphql_client, mock_successful_response):
        """Query with variables should include them in request"""
        with patch("httpx.AsyncClient") as mock_client:
            mock_response = MagicMock()
            mock_response.status_code = 200
            mock_response.json.return_value = mock_successful_response
            mock_response.raise_for_status = MagicMock()
            
            post_mock = AsyncMock(return_value=mock_response)
            mock_client.return_value.__aenter__.return_value.post = post_mock
            
            with patch.object(graphql_client._token_manager, 'get_token', return_value="test_token"):
                await graphql_client.execute(
                    "query($id: ID!) { node(id: $id) { id } }",
                    variables={"id": "123"}
                )
            
            # Check that variables were passed
            call_args = post_mock.call_args
            assert call_args[1]["json"]["variables"] == {"id": "123"}


class TestErrorHandling:
    """Test error handling"""
    
    @pytest.mark.asyncio
    async def test_graphql_errors_raise_exception(self, graphql_client):
        """GraphQL errors in response should raise exception"""
        error_response = {
            "errors": [
                {"message": "Field 'invalid' doesn't exist"}
            ]
        }
        
        with patch("httpx.AsyncClient") as mock_client:
            mock_response = MagicMock()
            mock_response.status_code = 200
            mock_response.json.return_value = error_response
            mock_response.raise_for_status = MagicMock()
            
            mock_client.return_value.__aenter__.return_value.post = AsyncMock(
                return_value=mock_response
            )
            
            with patch.object(graphql_client._token_manager, 'get_token', return_value="test_token"):
                with pytest.raises(ShopifyGraphQLError, match="GraphQL errors"):
                    await graphql_client.execute("query { invalid }")
    
    @pytest.mark.asyncio
    async def test_throttle_error_raises_rate_limit_error(self, graphql_client):
        """Throttle error should raise ShopifyRateLimitError"""
        error_response = {
            "errors": [
                {"message": "Throttled"}
            ]
        }
        
        with patch("httpx.AsyncClient") as mock_client:
            mock_response = MagicMock()
            mock_response.status_code = 200
            mock_response.json.return_value = error_response
            mock_response.raise_for_status = MagicMock()
            
            mock_client.return_value.__aenter__.return_value.post = AsyncMock(
                return_value=mock_response
            )
            
            with patch.object(graphql_client._token_manager, 'get_token', return_value="test_token"):
                with pytest.raises(ShopifyRateLimitError):
                    await graphql_client.execute("query { shop { name } }")


class TestRateLimiting:
    """Test rate limit handling"""
    
    @pytest.mark.asyncio
    async def test_low_points_triggers_wait(self, graphql_client):
        """Low available points should trigger wait"""
        low_points_response = {
            "data": {"shop": {"name": "Test"}},
            "extensions": {
                "cost": {
                    "requestedQueryCost": 5,
                    "actualQueryCost": 5,
                    "throttleStatus": {
                        "maximumAvailable": 1000,
                        "currentlyAvailable": 50,  # Low!
                        "restoreRate": 50
                    }
                }
            }
        }
        
        with patch("httpx.AsyncClient") as mock_client:
            mock_response = MagicMock()
            mock_response.status_code = 200
            mock_response.json.return_value = low_points_response
            mock_response.raise_for_status = MagicMock()
            
            mock_client.return_value.__aenter__.return_value.post = AsyncMock(
                return_value=mock_response
            )
            
            with patch.object(graphql_client._token_manager, 'get_token', return_value="test_token"):
                with patch("asyncio.sleep") as mock_sleep:
                    await graphql_client.execute("query { shop { name } }")
                    
                    # Should have slept to restore points
                    assert mock_sleep.called
                    assert graphql_client._total_throttle_waits == 1


class TestRetryLogic:
    """Test retry with exponential backoff"""
    
    @pytest.mark.asyncio
    async def test_retry_on_500_error(self, graphql_client, mock_successful_response):
        """500 error should trigger retry"""
        with patch("httpx.AsyncClient") as mock_client:
            # First call fails, second succeeds
            error_response = MagicMock()
            error_response.status_code = 500
            error_response.text = "Internal Server Error"
            error_response.raise_for_status.side_effect = Exception("HTTP 500")
            
            success_response = MagicMock()
            success_response.status_code = 200
            success_response.json.return_value = mock_successful_response
            success_response.raise_for_status = MagicMock()
            
            mock_client.return_value.__aenter__.return_value.post = AsyncMock(
                side_effect=[error_response, success_response]
            )
            
            with patch.object(graphql_client._token_manager, 'get_token', return_value="test_token"):
                with patch("asyncio.sleep"):  # Skip actual sleep
                    result = await graphql_client.execute("query { shop { name } }")
            
            assert result == {"shop": {"name": "Test Shop"}}
            assert graphql_client._total_retries == 1
    
    @pytest.mark.asyncio
    async def test_max_retries_exceeded_raises_error(self, graphql_client):
        """Exceeding max retries should raise error"""
        graphql_client._max_retries = 2  # Reduce for faster test
        
        with patch("httpx.AsyncClient") as mock_client:
            error_response = MagicMock()
            error_response.status_code = 500
            error_response.text = "Error"
            error_response.raise_for_status.side_effect = Exception("HTTP 500")
            
            mock_client.return_value.__aenter__.return_value.post = AsyncMock(
                return_value=error_response
            )
            
            with patch.object(graphql_client._token_manager, 'get_token', return_value="test_token"):
                with patch("asyncio.sleep"):
                    with pytest.raises(ShopifyGraphQLError, match="Server error"):
                        await graphql_client.execute("query { shop { name } }")


class TestStats:
    """Test statistics tracking"""
    
    @pytest.mark.asyncio
    async def test_stats_track_queries(self, graphql_client, mock_successful_response):
        """Stats should track total queries"""
        with patch("httpx.AsyncClient") as mock_client:
            mock_response = MagicMock()
            mock_response.status_code = 200
            mock_response.json.return_value = mock_successful_response
            mock_response.raise_for_status = MagicMock()
            
            mock_client.return_value.__aenter__.return_value.post = AsyncMock(
                return_value=mock_response
            )
            
            with patch.object(graphql_client._token_manager, 'get_token', return_value="test_token"):
                await graphql_client.execute("query { shop { name } }")
                await graphql_client.execute("query { shop { name } }")
            
            stats = graphql_client.get_stats()
            assert stats["total_queries"] == 2
