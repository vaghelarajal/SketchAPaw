"""
Shopify Admin GraphQL Client

Provides a robust GraphQL client with:
- Automatic rate limit handling
- Retry logic with exponential backoff
- Query cost monitoring
- Token management integration
"""

import asyncio
import random
import time
import logging
from typing import Any, Dict, Optional
import httpx
from app.config import settings
from app.services.shopify.token_manager import get_token_manager

logger = logging.getLogger(__name__)


class ShopifyGraphQLError(Exception):
    """Base exception for GraphQL errors"""
    pass


class ShopifyRateLimitError(ShopifyGraphQLError):
    """Raised when rate limit is hit"""
    pass


class ShopifyGraphQLClient:
    """
    Shopify Admin GraphQL API Client with smart rate limiting.
    
    Features:
    - Automatic token management
    - Rate limit detection and backoff
    - Retry logic for transient errors
    - Query cost monitoring
    - Thread-safe execution
    """
    
    def __init__(self):
        """Initialize GraphQL client"""
        self._lock = asyncio.Lock()
        self._min_available_points = settings.shopify_min_graphql_points
        self._max_retries = settings.shopify_graphql_max_retries
        self._token_manager = get_token_manager()
        
        # Stats for monitoring
        self._total_queries = 0
        self._total_retries = 0
        self._total_throttle_waits = 0
        
        logger.info(
            f"ShopifyGraphQLClient initialized: "
            f"min_points={self._min_available_points}, "
            f"max_retries={self._max_retries}"
        )
    
    async def execute(
        self,
        query: str,
        variables: Optional[Dict[str, Any]] = None,
        operation_name: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Execute a GraphQL query with automatic rate limiting and retry.
        
        Args:
            query: GraphQL query string
            variables: Optional query variables
            operation_name: Optional operation name for logging
            
        Returns:
            dict: Query result data
            
        Raises:
            ShopifyGraphQLError: If query fails after retries
            ShopifyRateLimitError: If rate limit cannot be handled
        """
        async with self._lock:
            return await self._execute_with_backoff(query, variables or {}, operation_name)
    
    async def _execute_with_backoff(
        self,
        query: str,
        variables: Dict[str, Any],
        operation_name: Optional[str]
    ) -> Dict[str, Any]:
        """
        Execute query with exponential backoff retry logic.
        
        Args:
            query: GraphQL query string
            variables: Query variables
            operation_name: Operation name for logging
            
        Returns:
            dict: Query result data
            
        Raises:
            ShopifyGraphQLError: If all retries fail
        """
        delay = 0.75  # Initial delay in seconds
        last_error = None
        
        for attempt in range(self._max_retries):
            try:
                result = await self._send_query(query, variables, operation_name)
                
                # Success!
                if attempt > 0:
                    logger.info(f"Query succeeded on attempt {attempt + 1}")
                
                return result
            
            except ShopifyRateLimitError as e:
                # Rate limit hit, need to back off
                self._total_retries += 1
                last_error = e
                
                if attempt >= self._max_retries - 1:
                    logger.error(f"Rate limit persists after {attempt + 1} attempts")
                    raise
                
                # Wait with jitter
                wait_time = delay + random.uniform(0, 1.5)
                logger.warning(
                    f"Rate limit hit, attempt {attempt + 1}/{self._max_retries}, "
                    f"waiting {wait_time:.2f}s"
                )
                await asyncio.sleep(wait_time)
                delay = min(delay * 2, 30)  # Cap at 30 seconds
            
            except httpx.HTTPStatusError as e:
                # HTTP error (500, 502, 503, 504)
                self._total_retries += 1
                last_error = e
                
                if e.response.status_code == 429:
                    # Explicit rate limit response
                    if attempt >= self._max_retries - 1:
                        raise ShopifyRateLimitError("Rate limit (429) after retries") from e
                
                elif e.response.status_code in (500, 502, 503, 504):
                    # Server error, retry with backoff
                    if attempt >= self._max_retries - 1:
                        raise ShopifyGraphQLError(
                            f"Server error {e.response.status_code} after retries"
                        ) from e
                else:
                    # Other HTTP error, don't retry
                    raise ShopifyGraphQLError(
                        f"HTTP {e.response.status_code}: {e.response.text}"
                    ) from e
                
                wait_time = delay + random.uniform(0, 1.5)
                logger.warning(
                    f"HTTP {e.response.status_code}, attempt {attempt + 1}/{self._max_retries}, "
                    f"waiting {wait_time:.2f}s"
                )
                await asyncio.sleep(wait_time)
                delay = min(delay * 2, 30)
            
            except (httpx.RequestError, httpx.TimeoutException) as e:
                # Network/timeout error, retry
                self._total_retries += 1
                last_error = e
                
                if attempt >= self._max_retries - 1:
                    raise ShopifyGraphQLError(f"Network error after retries: {e}") from e
                
                wait_time = delay + random.uniform(0, 1.5)
                logger.warning(
                    f"Network error, attempt {attempt + 1}/{self._max_retries}, "
                    f"waiting {wait_time:.2f}s"
                )
                await asyncio.sleep(wait_time)
                delay = min(delay * 2, 30)
        
        # Should not reach here, but just in case
        raise ShopifyGraphQLError(f"Failed after {self._max_retries} attempts") from last_error
    
    async def _send_query(
        self,
        query: str,
        variables: Dict[str, Any],
        operation_name: Optional[str]
    ) -> Dict[str, Any]:
        """
        Send a single GraphQL query to Shopify.
        
        Args:
            query: GraphQL query string
            variables: Query variables
            operation_name: Operation name for logging
            
        Returns:
            dict: Query result data
            
        Raises:
            ShopifyGraphQLError: If query has errors
            ShopifyRateLimitError: If rate limit detected
            httpx.HTTPStatusError: If HTTP error occurs
        """
        # Get valid access token
        token = await self._token_manager.get_token()
        
        # Prepare request
        url = settings.shopify_graphql_url
        headers = {
            "Content-Type": "application/json",
            "X-Shopify-Access-Token": token,
        }
        
        payload = {
            "query": query,
            "variables": variables,
        }
        
        # Log query (truncate for readability)
        query_preview = query.replace("\n", " ").strip()
        if len(query_preview) > 100:
            query_preview = query_preview[:100] + "..."
        
        op_name = operation_name or "query"
        logger.debug(f"Executing {op_name}: {query_preview}")
        
        # Send request
        start_time = time.time()
        
        async with httpx.AsyncClient(timeout=30.0) as client:
            response = await client.post(url, headers=headers, json=payload)
        
        duration_ms = int((time.time() - start_time) * 1000)
        self._total_queries += 1
        
        # Check HTTP status
        response.raise_for_status()
        
        # Parse response
        result = response.json()
        
        # Check for GraphQL errors
        errors = result.get("errors", [])
        if errors:
            error_messages = [err.get("message", str(err)) for err in errors]
            
            # Check if it's a throttle error
            if any("Throttled" in msg for msg in error_messages):
                raise ShopifyRateLimitError(f"GraphQL throttled: {error_messages}")
            
            raise ShopifyGraphQLError(f"GraphQL errors: {error_messages}")
        
        # Extract data
        data = result.get("data")
        if data is None:
            raise ShopifyGraphQLError("No data in response")
        
        # Check throttle status and handle proactively
        await self._handle_throttle_status(result, op_name)
        
        logger.debug(f"{op_name} completed in {duration_ms}ms")
        
        return data
    
    async def _handle_throttle_status(
        self,
        result: Dict[str, Any],
        operation_name: str
    ) -> None:
        """
        Check query cost and throttle status, wait if needed.
        
        Args:
            result: GraphQL response
            operation_name: Operation name for logging
        """
        extensions = result.get("extensions", {})
        cost = extensions.get("cost", {})
        
        requested_cost = cost.get("requestedQueryCost", 0)
        actual_cost = cost.get("actualQueryCost", 0)
        throttle = cost.get("throttleStatus", {})
        
        if not throttle:
            # No throttle info, skip
            return
        
        max_available = throttle.get("maximumAvailable", 1000)
        currently_available = throttle.get("currentlyAvailable", 1000)
        restore_rate = throttle.get("restoreRate", 50)
        
        logger.debug(
            f"Query cost: requested={requested_cost}, actual={actual_cost}, "
            f"available={currently_available}/{max_available}, "
            f"restore={restore_rate}/s"
        )
        
        # If running low on points, wait for replenishment
        if currently_available < self._min_available_points:
            self._total_throttle_waits += 1
            
            # Calculate how long to wait
            points_needed = self._min_available_points - currently_available
            sleep_seconds = max(points_needed / restore_rate, 0.5)
            sleep_seconds = min(sleep_seconds, 10)  # Cap at 10 seconds
            
            logger.warning(
                f"⚠️  Throttle: {currently_available} points available, "
                f"waiting {sleep_seconds:.2f}s to restore {points_needed} points"
            )
            
            await asyncio.sleep(sleep_seconds)
    
    def get_stats(self) -> Dict[str, Any]:
        """
        Get client statistics for monitoring.
        
        Returns:
            dict: Client statistics
        """
        return {
            "total_queries": self._total_queries,
            "total_retries": self._total_retries,
            "total_throttle_waits": self._total_throttle_waits,
            "token_info": self._token_manager.get_token_info(),
        }


# Global singleton instance
_graphql_client: Optional[ShopifyGraphQLClient] = None


def get_graphql_client() -> ShopifyGraphQLClient:
    """
    Get the global ShopifyGraphQLClient singleton instance.
    
    Returns:
        ShopifyGraphQLClient: Global GraphQL client instance
    """
    global _graphql_client
    
    if _graphql_client is None:
        _graphql_client = ShopifyGraphQLClient()
    
    return _graphql_client
