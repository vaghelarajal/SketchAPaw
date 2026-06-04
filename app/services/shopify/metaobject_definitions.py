"""
Shopify Metaobject Definition Schemas

Defines the structure for metaobjects used by SketchAPaw.
These are like database table schemas in Shopify.
"""

from typing import Dict, List, Any


# Metaobject type identifiers
IMAGE_JOB_TYPE = "$app:sap_image_job"
GENERATION_QUOTA_TYPE = "$app:sap_generation_quota"


def get_image_job_definition() -> Dict[str, Any]:
    """
    Get metaobject definition for image generation jobs.
    
    This stores each portrait generation request with:
    - Job tracking information
    - Input images and settings
    - Output results
    - Status and error tracking
    
    Returns:
        dict: Metaobject definition for image jobs
    """
    return {
        "type": IMAGE_JOB_TYPE,
        "name": "SketchAPaw Image Job",
        "description": "Stores AI pet portrait generation jobs",
        "access": {
            "admin": "MERCHANT_READ_WRITE",
            "storefront": "NONE"  # Not accessible from public store
        },
        "fieldDefinitions": [
            {
                "key": "job_id",
                "name": "Job ID",
                "description": "Unique identifier for this job",
                "type": "single_line_text_field",
                "required": True,
                "validations": []
            },
            {
                "key": "customer_id",
                "name": "Customer ID",
                "description": "Shopify customer ID or guest token",
                "type": "single_line_text_field",
                "required": True,
                "validations": []
            },
            {
                "key": "is_guest",
                "name": "Is Guest",
                "description": "Whether this is a guest user",
                "type": "boolean",
                "required": True,
                "validations": []
            },
            {
                "key": "pet_image_url",
                "name": "Pet Image URL",
                "description": "Original pet photo URL",
                "type": "url",
                "required": True,
                "validations": []
            },
            {
                "key": "reference_image_url",
                "name": "Reference Image URL",
                "description": "Reference style image URL",
                "type": "url",
                "required": True,
                "validations": []
            },
            {
                "key": "output_image_url",
                "name": "Output Image URL",
                "description": "Generated portrait URL (populated after completion)",
                "type": "url",
                "required": False,
                "validations": []
            },
            {
                "key": "style",
                "name": "Art Style",
                "description": "Selected art style (e.g., Pop Art, Watercolor)",
                "type": "single_line_text_field",
                "required": True,
                "validations": []
            },
            {
                "key": "status",
                "name": "Status",
                "description": "Job status: pending, processing, completed, failed",
                "type": "single_line_text_field",
                "required": True,
                "validations": []
            },
            {
                "key": "created_at",
                "name": "Created At",
                "description": "When the job was created",
                "type": "date_time",
                "required": True,
                "validations": []
            },
            {
                "key": "completed_at",
                "name": "Completed At",
                "description": "When the job finished (success or failure)",
                "type": "date_time",
                "required": False,
                "validations": []
            },
            {
                "key": "error_message",
                "name": "Error Message",
                "description": "Error details if job failed",
                "type": "multi_line_text_field",
                "required": False,
                "validations": []
            },
            {
                "key": "error_code",
                "name": "Error Code",
                "description": "Error code if job failed",
                "type": "single_line_text_field",
                "required": False,
                "validations": []
            },
            {
                "key": "generation_time_ms",
                "name": "Generation Time (ms)",
                "description": "Time taken to generate portrait in milliseconds",
                "type": "number_integer",
                "required": False,
                "validations": []
            },
            {
                "key": "size",
                "name": "Image Size",
                "description": "Output image dimensions (e.g., 1024x1024)",
                "type": "single_line_text_field",
                "required": True,
                "validations": []
            },
            {
                "key": "output_format",
                "name": "Output Format",
                "description": "Output image format (webp, png, jpg)",
                "type": "single_line_text_field",
                "required": True,
                "validations": []
            },
            {
                "key": "metadata",
                "name": "Metadata",
                "description": "Additional job settings and context (JSON)",
                "type": "json",
                "required": False,
                "validations": []
            }
        ]
    }


def get_generation_quota_definition() -> Dict[str, Any]:
    """
    Get metaobject definition for generation quotas.
    
    This tracks how many portrait generations a customer/guest has used
    to enforce daily limits and prevent abuse.
    
    Returns:
        dict: Metaobject definition for generation quotas
    """
    return {
        "type": GENERATION_QUOTA_TYPE,
        "name": "SketchAPaw Generation Quota",
        "description": "Tracks daily generation limits for customers and guests",
        "access": {
            "admin": "MERCHANT_READ_WRITE",
            "storefront": "NONE"
        },
        "fieldDefinitions": [
            {
                "key": "customer_id",
                "name": "Customer ID",
                "description": "Shopify customer ID or guest token",
                "type": "single_line_text_field",
                "required": True,
                "validations": []
            },
            {
                "key": "is_guest",
                "name": "Is Guest",
                "description": "Whether this is a guest user",
                "type": "boolean",
                "required": True,
                "validations": []
            },
            {
                "key": "daily_count",
                "name": "Daily Count",
                "description": "Number of generations used today",
                "type": "number_integer",
                "required": True,
                "validations": [
                    {
                        "name": "min",
                        "value": "0"
                    }
                ]
            },
            {
                "key": "last_reset_date",
                "name": "Last Reset Date",
                "description": "Date when quota was last reset (YYYY-MM-DD)",
                "type": "date",
                "required": True,
                "validations": []
            },
            {
                "key": "total_count",
                "name": "Total Count",
                "description": "Total generations all-time",
                "type": "number_integer",
                "required": True,
                "validations": [
                    {
                        "name": "min",
                        "value": "0"
                    }
                ]
            },
            {
                "key": "quota_limit",
                "name": "Quota Limit",
                "description": "Maximum generations allowed per day",
                "type": "number_integer",
                "required": True,
                "validations": [
                    {
                        "name": "min",
                        "value": "1"
                    }
                ]
            },
            {
                "key": "last_generation_at",
                "name": "Last Generation At",
                "description": "Timestamp of most recent generation",
                "type": "date_time",
                "required": False,
                "validations": []
            },
            {
                "key": "created_at",
                "name": "Created At",
                "description": "When this quota record was created",
                "type": "date_time",
                "required": True,
                "validations": []
            },
            {
                "key": "updated_at",
                "name": "Updated At",
                "description": "Last update timestamp",
                "type": "date_time",
                "required": True,
                "validations": []
            }
        ]
    }


def get_all_definitions() -> List[Dict[str, Any]]:
    """
    Get all metaobject definitions for SketchAPaw.
    
    Returns:
        list: List of all metaobject definitions
    """
    return [
        get_image_job_definition(),
        get_generation_quota_definition()
    ]


# GraphQL mutation templates

CREATE_METAOBJECT_DEFINITION_MUTATION = """
mutation CreateMetaobjectDefinition($definition: MetaobjectDefinitionCreateInput!) {
  metaobjectDefinitionCreate(definition: $definition) {
    metaobjectDefinition {
      id
      type
      name
      description
      fieldDefinitions {
        key
        name
        type {
          name
        }
        required
      }
      access {
        admin
        storefront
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

CHECK_DEFINITION_EXISTS_QUERY = """
query CheckMetaobjectDefinition($type: String!) {
  metaobjectDefinitionByType(type: $type) {
    id
    type
    name
    fieldDefinitions {
      key
      name
      type {
        name
      }
    }
  }
}
"""

LIST_DEFINITIONS_QUERY = """
query ListMetaobjectDefinitions {
  metaobjectDefinitions(first: 50) {
    edges {
      node {
        id
        type
        name
        description
        fieldDefinitions {
          key
          name
          type {
            name
          }
        }
        access {
          admin
          storefront
        }
      }
    }
  }
}
"""
