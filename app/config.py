from pydantic_settings import BaseSettings
from typing import List


class Settings(BaseSettings):
    """Application settings loaded from environment variables"""
    
    # Application Environment
    app_env: str = "development"
    app_base_url: str = "http://localhost:8000"
    
    # OpenAI Configuration
    openai_api_key: str
    openai_image_model: str = "gpt-image-1"
    openai_max_concurrent_jobs: int = 2
    openai_max_retries: int = 4
    
    # Cloudinary Configuration (legacy - keeping for backward compatibility)
    cloudinary_cloud_name: str
    cloudinary_api_key: str
    cloudinary_api_secret: str
    
    # Shopify Configuration
    shopify_shop_domain: str = ""
    shopify_admin_access_token: str = ""
    shopify_app_secret: str = ""
    shopify_api_version: str = "2026-04"
    shopify_client_id: str = ""
    shopify_client_secret: str = ""
    
    # Shopify Rate Limiting
    shopify_min_graphql_points: int = 100
    shopify_graphql_max_retries: int = 6
    shopify_qa_list_page_size: int = 25
    shopify_status_poll_seconds: int = 3
    shopify_qa_refresh_seconds: int = 15
    
    # Guest Access Configuration
    guest_token_secret: str = ""
    max_guest_generations_per_day: int = 1
    max_customer_generations_per_day: int = 3
    
    # Image Processing Configuration
    max_image_size_mb: int = 10
    max_image_download_mb: int = 20
    allowed_image_formats: str = "jpg,jpeg,png,webp"
    
    # API Configuration
    api_host: str = "0.0.0.0"
    api_port: int = 8000
    debug: bool = True
    
    # CORS Configuration
    cors_origins: str = "http://localhost:3000,http://localhost:8000,http://localhost:5173"
    
    class Config:
        env_file = ".env"
        case_sensitive = False
    
    @property
    def allowed_formats_list(self) -> List[str]:
        """Get allowed image formats as a list"""
        return [fmt.strip().lower() for fmt in self.allowed_image_formats.split(",")]
    
    @property
    def max_image_size_bytes(self) -> int:
        """Get max image size in bytes"""
        return self.max_image_size_mb * 1024 * 1024
    
    @property
    def max_image_download_bytes(self) -> int:
        """Get max image download size in bytes"""
        return self.max_image_download_mb * 1024 * 1024
    
    @property
    def cors_origins_list(self) -> List[str]:
        """Get CORS origins as a list"""
        return [origin.strip() for origin in self.cors_origins.split(",")]
    
    @property
    def shopify_graphql_url(self) -> str:
        """Get Shopify GraphQL API URL"""
        if not self.shopify_shop_domain:
            return ""
        return f"https://{self.shopify_shop_domain}/admin/api/{self.shopify_api_version}/graphql.json"
    
    @property
    def is_shopify_configured(self) -> bool:
        """Check if Shopify is configured"""
        return bool(
            self.shopify_shop_domain 
            and self.shopify_admin_access_token 
            and self.shopify_app_secret
        )
    
    @property
    def is_guest_mode_enabled(self) -> bool:
        """Check if guest mode is enabled"""
        return bool(self.guest_token_secret)
    
    def validate_required_for_production(self) -> List[str]:
        """Validate required settings for production"""
        missing = []
        
        if self.app_env == "production":
            if not self.shopify_shop_domain:
                missing.append("SHOPIFY_SHOP_DOMAIN")
            if not self.shopify_admin_access_token:
                missing.append("SHOPIFY_ADMIN_ACCESS_TOKEN")
            if not self.shopify_app_secret:
                missing.append("SHOPIFY_APP_SECRET")
            if not self.guest_token_secret:
                missing.append("GUEST_TOKEN_SECRET")
        
        return missing


# Create global settings instance
settings = Settings()
