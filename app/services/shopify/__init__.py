"""
Shopify integration services

This package provides:
- Token management with automatic refresh
- GraphQL client with rate limit handling
- Query templates for common operations
- App proxy signature verification
- Metaobject definitions and CRUD operations
"""

from app.services.shopify.token_manager import ShopifyTokenManager
from app.services.shopify.graphql_client import ShopifyGraphQLClient
from app.services.shopify.auth import (
    ShopifyProxyContext,
    verify_app_proxy_signature,
    require_shopify_proxy,
    create_test_signature,
)
from app.services.shopify.metaobject_setup import (
    setup_all_definitions,
    verify_definitions,
    list_all_definitions,
)
from app.services.shopify.metaobject_service import (
    create_metaobject,
    update_metaobject,
    get_metaobject,
    get_metaobject_by_handle,
    delete_metaobject,
    query_metaobjects,
)

__all__ = [
    "ShopifyTokenManager",
    "ShopifyGraphQLClient",
    "ShopifyProxyContext",
    "verify_app_proxy_signature",
    "require_shopify_proxy",
    "create_test_signature",
    "setup_all_definitions",
    "verify_definitions",
    "list_all_definitions",
    "create_metaobject",
    "update_metaobject",
    "get_metaobject",
    "get_metaobject_by_handle",
    "delete_metaobject",
    "query_metaobjects",
]
