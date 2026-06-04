"""
Shopify Metaobject Service

CRUD operations for metaobjects (image jobs and generation quotas).
"""

import logging
from typing import Dict, Any, Optional, List
from datetime import datetime
from app.services.shopify.graphql_client import get_graphql_client
from app.services.shopify import metaobject_definitions as defs

logger = logging.getLogger(__name__)


class MetaobjectServiceError(Exception):
    """Raised when metaobject operations fail"""
    pass


# GraphQL Mutations and Queries

CREATE_METAOBJECT_MUTATION = """
mutation CreateMetaobject($metaobject: MetaobjectCreateInput!) {
  metaobjectCreate(metaobject: $metaobject) {
    metaobject {
      id
      handle
      type
      fields {
        key
        value
      }
    }
    userErrors {
      field
      message
      code
    }
  }
}
"""

UPDATE_METAOBJECT_MUTATION = """
mutation UpdateMetaobject($id: ID!, $metaobject: MetaobjectUpdateInput!) {
  metaobjectUpdate(id: $id, metaobject: $metaobject) {
    metaobject {
      id
      handle
      type
      fields {
        key
        value
      }
    }
    userErrors {
      field
      message
      code
    }
  }
}
"""

GET_METAOBJECT_BY_ID_QUERY = """
query GetMetaobject($id: ID!) {
  metaobject(id: $id) {
    id
    handle
    type
    fields {
      key
      value
    }
  }
}
"""

GET_METAOBJECT_BY_HANDLE_QUERY = """
query GetMetaobjectByHandle($type: String!, $handle: String!) {
  metaobjectByHandle(type: $type, handle: $handle) {
    id
    handle
    type
    fields {
      key
      value
    }
  }
}
"""

DELETE_METAOBJECT_MUTATION = """
mutation DeleteMetaobject($id: ID!) {
  metaobjectDelete(id: $id) {
    deletedId
    userErrors {
      field
      message
      code
    }
  }
}
"""

QUERY_METAOBJECTS = """
query QueryMetaobjects($type: String!, $first: Int!) {
  metaobjects(type: $type, first: $first) {
    edges {
      node {
        id
        handle
        type
        fields {
          key
          value
        }
      }
    }
    pageInfo {
      hasNextPage
      endCursor
    }
  }
}
"""


def parse_metaobject_fields(fields: List[Dict[str, Any]]) -> Dict[str, Any]:
    """
    Parse metaobject fields from GraphQL response into a dict.
    
    Args:
        fields: List of {key, value} objects from GraphQL
        
    Returns:
        dict: Parsed field values
    """
    parsed = {}
    for field in fields:
        key = field["key"]
        value = field["value"]
        
        # Parse JSON strings
        if value and isinstance(value, str):
            if value.lower() == "true":
                parsed[key] = True
            elif value.lower() == "false":
                parsed[key] = False
            elif value.isdigit():
                parsed[key] = int(value)
            else:
                parsed[key] = value
        else:
            parsed[key] = value
    
    return parsed


async def create_metaobject(
    metaobject_type: str,
    fields: Dict[str, Any],
    handle: Optional[str] = None
) -> Dict[str, Any]:
    """
    Create a new metaobject.
    
    Args:
        metaobject_type: Type of metaobject (e.g., "$app:sap_image_job")
        fields: Field values as key-value pairs
        handle: Optional handle (auto-generated if not provided)
        
    Returns:
        dict: Created metaobject
        
    Raises:
        MetaobjectServiceError: If creation fails
    """
    try:
        client = get_graphql_client()
        
        # Convert fields to GraphQL format
        field_list = []
        for key, value in fields.items():
            field_list.append({
                "key": key,
                "value": str(value) if value is not None else ""
            })
        
        # Build input
        metaobject_input = {
            "type": metaobject_type,
            "fields": field_list
        }
        
        if handle:
            metaobject_input["handle"] = handle
        
        # Execute mutation
        result = await client.execute(
            CREATE_METAOBJECT_MUTATION,
            variables={"metaobject": metaobject_input},
            operation_name="CreateMetaobject"
        )
        
        # Check for errors
        user_errors = result.get("metaobjectCreate", {}).get("userErrors", [])
        if user_errors:
            error_messages = [f"{err['field']}: {err['message']}" for err in user_errors]
            raise MetaobjectServiceError(f"Failed to create metaobject: {', '.join(error_messages)}")
        
        metaobject = result["metaobjectCreate"]["metaobject"]
        logger.info(f"Created metaobject: {metaobject['type']} (ID: {metaobject['id']})")
        
        return metaobject
        
    except Exception as e:
        logger.error(f"Error creating metaobject: {e}")
        raise MetaobjectServiceError(f"Failed to create metaobject: {e}")


async def update_metaobject(
    metaobject_id: str,
    fields: Dict[str, Any]
) -> Dict[str, Any]:
    """
    Update an existing metaobject.
    
    Args:
        metaobject_id: Metaobject ID (gid://...)
        fields: Fields to update
        
    Returns:
        dict: Updated metaobject
    """
    try:
        client = get_graphql_client()
        
        # Convert fields to GraphQL format
        field_list = []
        for key, value in fields.items():
            field_list.append({
                "key": key,
                "value": str(value) if value is not None else ""
            })
        
        # Execute mutation
        result = await client.execute(
            UPDATE_METAOBJECT_MUTATION,
            variables={
                "id": metaobject_id,
                "metaobject": {"fields": field_list}
            },
            operation_name="UpdateMetaobject"
        )
        
        # Check for errors
        user_errors = result.get("metaobjectUpdate", {}).get("userErrors", [])
        if user_errors:
            error_messages = [f"{err['field']}: {err['message']}" for err in user_errors]
            raise MetaobjectServiceError(f"Failed to update metaobject: {', '.join(error_messages)}")
        
        metaobject = result["metaobjectUpdate"]["metaobject"]
        logger.info(f"Updated metaobject: {metaobject_id}")
        
        return metaobject
        
    except Exception as e:
        logger.error(f"Error updating metaobject: {e}")
        raise MetaobjectServiceError(f"Failed to update metaobject: {e}")


async def get_metaobject(metaobject_id: str) -> Optional[Dict[str, Any]]:
    """
    Get a metaobject by ID.
    
    Args:
        metaobject_id: Metaobject ID (gid://...)
        
    Returns:
        dict: Metaobject or None if not found
    """
    try:
        client = get_graphql_client()
        
        result = await client.execute(
            GET_METAOBJECT_BY_ID_QUERY,
            variables={"id": metaobject_id},
            operation_name="GetMetaobject"
        )
        
        return result.get("metaobject")
        
    except Exception as e:
        logger.error(f"Error getting metaobject: {e}")
        raise MetaobjectServiceError(f"Failed to get metaobject: {e}")


async def get_metaobject_by_handle(
    metaobject_type: str,
    handle: str
) -> Optional[Dict[str, Any]]:
    """
    Get a metaobject by handle.
    
    Args:
        metaobject_type: Type of metaobject
        handle: Metaobject handle
        
    Returns:
        dict: Metaobject or None if not found
    """
    try:
        client = get_graphql_client()
        
        result = await client.execute(
            GET_METAOBJECT_BY_HANDLE_QUERY,
            variables={"type": metaobject_type, "handle": handle},
            operation_name="GetMetaobjectByHandle"
        )
        
        return result.get("metaobjectByHandle")
        
    except Exception as e:
        logger.error(f"Error getting metaobject by handle: {e}")
        raise MetaobjectServiceError(f"Failed to get metaobject: {e}")


async def delete_metaobject(metaobject_id: str) -> bool:
    """
    Delete a metaobject.
    
    Args:
        metaobject_id: Metaobject ID (gid://...)
        
    Returns:
        bool: True if deleted successfully
    """
    try:
        client = get_graphql_client()
        
        result = await client.execute(
            DELETE_METAOBJECT_MUTATION,
            variables={"id": metaobject_id},
            operation_name="DeleteMetaobject"
        )
        
        # Check for errors
        user_errors = result.get("metaobjectDelete", {}).get("userErrors", [])
        if user_errors:
            error_messages = [f"{err['field']}: {err['message']}" for err in user_errors]
            raise MetaobjectServiceError(f"Failed to delete metaobject: {', '.join(error_messages)}")
        
        deleted_id = result["metaobjectDelete"]["deletedId"]
        logger.info(f"Deleted metaobject: {deleted_id}")
        
        return True
        
    except Exception as e:
        logger.error(f"Error deleting metaobject: {e}")
        raise MetaobjectServiceError(f"Failed to delete metaobject: {e}")


async def query_metaobjects(
    metaobject_type: str,
    limit: int = 50
) -> List[Dict[str, Any]]:
    """
    Query metaobjects of a specific type.
    
    Args:
        metaobject_type: Type to query
        limit: Maximum number to return
        
    Returns:
        list: List of metaobjects
    """
    try:
        client = get_graphql_client()
        
        result = await client.execute(
            QUERY_METAOBJECTS,
            variables={"type": metaobject_type, "first": limit},
            operation_name="QueryMetaobjects"
        )
        
        metaobjects = []
        for edge in result.get("metaobjects", {}).get("edges", []):
            metaobjects.append(edge["node"])
        
        return metaobjects
        
    except Exception as e:
        logger.error(f"Error querying metaobjects: {e}")
        raise MetaobjectServiceError(f"Failed to query metaobjects: {e}")
