"""
Shopify GraphQL Query Templates

Common GraphQL queries used throughout the application.
"""

# Query to get current app installation and access scopes
GET_APP_SCOPES = """
query GetAppScopes {
  currentAppInstallation {
    id
    accessScopes {
      handle
      description
    }
  }
}
"""

# Query to get metaobject definitions
GET_METAOBJECT_DEFINITIONS = """
query GetMetaobjectDefinitions($first: Int!) {
  metaobjectDefinitions(first: $first) {
    edges {
      node {
        id
        name
        type
        description
        fieldDefinitions {
          key
          name
          type {
            name
          }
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

# Query to get shop information
GET_SHOP_INFO = """
query GetShopInfo {
  shop {
    id
    name
    email
    myshopifyDomain
    plan {
      displayName
    }
  }
}
"""

# Query to check API health
GET_API_VERSION = """
query GetAPIVersion {
  currentAppInstallation {
    id
  }
  shop {
    name
  }
}
"""

# Staged Uploads Mutation
CREATE_STAGED_UPLOAD_MUTATION = """
mutation CreateStagedUpload($input: [StagedUploadInput!]!) {
  stagedUploadsCreate(input: $input) {
    stagedTargets {
      url
      resourceUrl
      parameters {
        name
        value
      }
    }
    userErrors {
      field
      message
    }
  }
}
"""
