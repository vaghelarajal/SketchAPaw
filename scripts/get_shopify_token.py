"""
Script to generate Shopify Admin API Access Token using client credentials
"""

import httpx
import sys
from pathlib import Path

# Add parent directory to path to import config
sys.path.insert(0, str(Path(__file__).parent.parent))

from app.config import settings


def get_shopify_admin_token():
    """
    Generate Admin API access token using client credentials grant
    
    Required scopes are defined in your Shopify app configuration
    """
    
    if not settings.shopify_shop_domain:
        print("❌ Error: SHOPIFY_SHOP_DOMAIN not configured in .env")
        return None
    
    if not settings.shopify_client_id or not settings.shopify_client_secret:
        print("❌ Error: SHOPIFY_CLIENT_ID and SHOPIFY_CLIENT_SECRET required")
        return None
    
    url = f"https://{settings.shopify_shop_domain}/admin/oauth/access_token"
    
    data = {
        "grant_type": "client_credentials",
        "client_id": settings.shopify_client_id,
        "client_secret": settings.shopify_client_secret,
    }
    
    print("=" * 70)
    print("Shopify Admin API Token Generator")
    print("=" * 70)
    print(f"\nShop Domain: {settings.shopify_shop_domain}")
    print(f"Client ID: {settings.shopify_client_id}")
    print(f"API Version: {settings.shopify_api_version}")
    print("\nRequesting access token...")
    
    try:
        with httpx.Client(timeout=30.0) as client:
            response = client.post(
                url,
                headers={"Content-Type": "application/x-www-form-urlencoded"},
                data=data,
            )
        
        if response.status_code == 200:
            result = response.json()
            
            access_token = result.get("access_token")
            scope = result.get("scope")
            expires_in = result.get("expires_in")
            
            print("\n✅ SUCCESS! Access token generated:")
            print("-" * 70)
            print(f"Access Token: {access_token}")
            print(f"Scopes: {scope}")
            print(f"Expires In: {expires_in} seconds ({expires_in // 3600} hours)")
            print("-" * 70)
            
            print("\n📝 Next Steps:")
            print("1. Copy the access token above")
            print("2. Add it to your .env file:")
            print(f"   SHOPIFY_ADMIN_ACCESS_TOKEN={access_token}")
            print("3. Restart your FastAPI server")
            
            return access_token
        else:
            print(f"\n❌ Error: {response.status_code}")
            print(f"Response: {response.text}")
            
            if response.status_code == 401:
                print("\n💡 Possible issues:")
                print("   - Client ID or Client Secret is incorrect")
                print("   - App not installed on the shop")
            elif response.status_code == 400:
                print("\n💡 Possible issues:")
                print("   - Shop domain is incorrect")
                print("   - Client credentials grant not enabled")
            
            return None
    
    except httpx.RequestError as e:
        print(f"\n❌ Network Error: {e}")
        print("\n💡 Possible issues:")
        print("   - Shop domain is incorrect")
        print("   - No internet connection")
        print("   - Shopify API is down")
        return None


if __name__ == "__main__":
    token = get_shopify_admin_token()
    
    if token:
        print("\n" + "=" * 70)
        print("✅ Token generation complete!")
        print("=" * 70)
    else:
        print("\n" + "=" * 70)
        print("❌ Token generation failed")
        print("=" * 70)
        sys.exit(1)
