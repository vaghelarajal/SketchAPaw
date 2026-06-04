"""
Shopify Metaobject Setup

Idempotent setup function to create metaobject definitions.
Safe to run multiple times - won't create duplicates.
"""

import logging
from typing import Dict, List, Any, Optional
from app.services.shopify.graphql_client import get_graphql_client
from app.services.shopify import metaobject_definitions as defs

logger = logging.getLogger(__name__)


class MetaobjectSetupError(Exception):
    """Raised when metaobject setup fails"""
    pass


async def check_definition_exists(definition_type: str) -> Optional[Dict[str, Any]]:
    """
    Check if a metaobject definition already exists.
    
    Args:
        definition_type: The metaobject type to check (e.g., "$app:sap_image_job")
        
    Returns:
        dict: Existing definition if found, None otherwise
    """
    try:
        client = get_graphql_client()
        result = await client.execute(
            defs.CHECK_DEFINITION_EXISTS_QUERY,
            variables={"type": definition_type},
            operation_name="CheckMetaobjectDefinition"
        )
        
        existing = result.get("metaobjectDefinitionByType")
        if existing:
            logger.info(f"✓ Metaobject definition '{definition_type}' already exists")
            return existing
        
        logger.info(f"✗ Metaobject definition '{definition_type}' does not exist")
        return None
        
    except Exception as e:
        logger.error(f"Error checking definition '{definition_type}': {e}")
        raise MetaobjectSetupError(f"Failed to check definition: {e}")


async def create_definition(definition: Dict[str, Any]) -> Dict[str, Any]:
    """
    Create a metaobject definition.
    
    Args:
        definition: Definition schema from metaobject_definitions.py
        
    Returns:
        dict: Created definition
        
    Raises:
        MetaobjectSetupError: If creation fails
    """
    definition_type = definition["type"]
    
    try:
        client = get_graphql_client()
        
        # Convert definition to GraphQL input format
        graphql_input = {
            "type": definition["type"],
            "name": definition["name"],
            "description": definition.get("description", ""),
            "access": {
                "admin": definition["access"]["admin"],
                "storefront": definition["access"]["storefront"]
            },
            "fieldDefinitions": []
        }
        
        # Convert field definitions
        for field in definition["fieldDefinitions"]:
            field_input = {
                "key": field["key"],
                "name": field["name"],
                "type": field["type"],
                "required": field["required"]
            }
            
            if field.get("description"):
                field_input["description"] = field["description"]
            
            if field.get("validations"):
                field_input["validations"] = field["validations"]
            
            graphql_input["fieldDefinitions"].append(field_input)
        
        # Execute mutation
        result = await client.execute(
            defs.CREATE_METAOBJECT_DEFINITION_MUTATION,
            variables={"definition": graphql_input},
            operation_name="CreateMetaobjectDefinition"
        )
        
        # Check for errors
        user_errors = result.get("metaobjectDefinitionCreate", {}).get("userErrors", [])
        if user_errors:
            error_messages = [f"{err['field']}: {err['message']}" for err in user_errors]
            raise MetaobjectSetupError(f"Failed to create '{definition_type}': {', '.join(error_messages)}")
        
        created = result["metaobjectDefinitionCreate"]["metaobjectDefinition"]
        logger.info(f"✓ Created metaobject definition '{definition_type}'")
        return created
        
    except Exception as e:
        logger.error(f"Error creating definition '{definition_type}': {e}")
        raise MetaobjectSetupError(f"Failed to create definition: {e}")


async def setup_definition(definition: Dict[str, Any]) -> Dict[str, Any]:
    """
    Setup a metaobject definition (idempotent).
    
    Checks if definition exists, creates only if needed.
    
    Args:
        definition: Definition schema from metaobject_definitions.py
        
    Returns:
        dict: Existing or newly created definition
    """
    definition_type = definition["type"]
    
    # Check if already exists
    existing = await check_definition_exists(definition_type)
    if existing:
        logger.info(f"Skipping '{definition_type}' - already exists")
        return existing
    
    # Create new definition
    logger.info(f"Creating metaobject definition '{definition_type}'...")
    return await create_definition(definition)


async def setup_all_definitions() -> Dict[str, Any]:
    """
    Setup all metaobject definitions for SketchAPaw.
    
    This is idempotent - safe to run multiple times.
    Will skip definitions that already exist.
    
    Returns:
        dict: Summary of setup results
    """
    logger.info("=" * 60)
    logger.info("Setting up SketchAPaw metaobject definitions...")
    logger.info("=" * 60)
    
    results = {
        "success": True,
        "definitions": [],
        "created": 0,
        "skipped": 0,
        "errors": []
    }
    
    all_definitions = defs.get_all_definitions()
    
    for definition in all_definitions:
        definition_type = definition["type"]
        definition_name = definition["name"]
        
        try:
            logger.info(f"\nProcessing: {definition_name} ({definition_type})")
            
            # Check if exists
            existing = await check_definition_exists(definition_type)
            
            if existing:
                results["skipped"] += 1
                results["definitions"].append({
                    "type": definition_type,
                    "name": definition_name,
                    "status": "skipped",
                    "id": existing["id"]
                })
            else:
                # Create new
                created = await create_definition(definition)
                results["created"] += 1
                results["definitions"].append({
                    "type": definition_type,
                    "name": definition_name,
                    "status": "created",
                    "id": created["id"]
                })
            
        except Exception as e:
            logger.error(f"Failed to setup '{definition_type}': {e}")
            results["success"] = False
            results["errors"].append({
                "type": definition_type,
                "error": str(e)
            })
    
    # Summary
    logger.info("\n" + "=" * 60)
    logger.info("Setup Summary:")
    logger.info(f"  Created: {results['created']}")
    logger.info(f"  Skipped (already exists): {results['skipped']}")
    logger.info(f"  Errors: {len(results['errors'])}")
    logger.info("=" * 60)
    
    if results["errors"]:
        logger.error("Errors occurred during setup:")
        for error in results["errors"]:
            logger.error(f"  - {error['type']}: {error['error']}")
        results["success"] = False
    else:
        logger.info("✓ All metaobject definitions are ready!")
    
    return results


async def list_all_definitions() -> List[Dict[str, Any]]:
    """
    List all metaobject definitions in the store.
    
    Returns:
        list: All metaobject definitions
    """
    try:
        client = get_graphql_client()
        result = await client.execute(
            defs.LIST_DEFINITIONS_QUERY,
            operation_name="ListMetaobjectDefinitions"
        )
        
        definitions = []
        for edge in result.get("metaobjectDefinitions", {}).get("edges", []):
            definitions.append(edge["node"])
        
        return definitions
        
    except Exception as e:
        logger.error(f"Error listing definitions: {e}")
        raise MetaobjectSetupError(f"Failed to list definitions: {e}")


async def verify_definitions() -> Dict[str, Any]:
    """
    Verify that all required definitions exist and are accessible.
    
    Returns:
        dict: Verification results
    """
    logger.info("Verifying metaobject definitions...")
    
    results = {
        "success": True,
        "definitions": [],
        "missing": []
    }
    
    required_types = [defs.IMAGE_JOB_TYPE, defs.GENERATION_QUOTA_TYPE]
    
    for definition_type in required_types:
        existing = await check_definition_exists(definition_type)
        
        if existing:
            results["definitions"].append({
                "type": definition_type,
                "id": existing["id"],
                "status": "found"
            })
            logger.info(f"✓ {definition_type} - OK")
        else:
            results["missing"].append(definition_type)
            results["success"] = False
            logger.error(f"✗ {definition_type} - MISSING")
    
    if results["success"]:
        logger.info("✓ All required definitions verified!")
    else:
        logger.error(f"✗ Missing definitions: {results['missing']}")
    
    return results
