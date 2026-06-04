from typing import Optional, List
from app.models.schemas import (
    ArtworkStyle, 
    BackgroundCollection, 
    PersonalizationOptions
)


class PromptBuilder:
    """Service for building dynamic prompts for GPT Image generation"""
    
    @staticmethod
    def build_prompt(
        style: ArtworkStyle,
        background: Optional[BackgroundCollection] = None,
        personalization: Optional[PersonalizationOptions] = None,
        decorations: Optional[List[str]] = None,
        accessories: Optional[List[str]] = None
    ) -> str:
        """
        Build a detailed prompt for GPT Image generation
        
        Args:
            style: Artwork style to apply
            background: Background collection
            personalization: Personalization options
            decorations: List of decorations
            accessories: List of accessories
            
        Returns:
            Complete prompt string
        """
        prompt_parts = []
        
        # Core instruction
        prompt_parts.append(
            "Use Image 1 as the primary customer pet photo. It may contain one pet or multiple pets. "
            "Create a premium custom pet portrait that includes every clearly visible pet from Image 1. "
            "Preserve each pet's species, coat color, markings, face shape, pose, and emotional expression."
        )
        
        prompt_parts.append(
            "\nUse Image 2 only as the visual style/reference image. Do not copy any animals, people, "
            "objects, text, or unrelated subjects from Image 2."
        )
        
        # Artwork style
        prompt_parts.append(f"\nArtwork style: {style.value}.")
        
        # Background collection
        if background:
            prompt_parts.append(f"Background collection: {background.value}.")
        
        # Personalization
        if personalization:
            if personalization.pet_names:
                names = '", "'.join(personalization.pet_names)
                placement = personalization.name_placement.value if personalization.name_placement else "bottom"
                font = personalization.font_style or "elegant"
                prompt_parts.append(
                    f'Personalization: Add the pet name(s) "{names}" at the {placement} using a {font} font.'
                )
            
            if personalization.decorative_symbols:
                symbols = ", ".join(personalization.decorative_symbols)
                prompt_parts.append(f"Include decorative symbols: {symbols}.")
        
        # Decorations
        if decorations:
            deco_text = ", ".join(decorations)
            prompt_parts.append(f"Decorations: Include {deco_text}.")
        
        # Accessories
        if accessories:
            acc_text = ", ".join(accessories)
            prompt_parts.append(f"Accessories: Include {acc_text}.")
        
        # Mood and quality requirements
        prompt_parts.append(
            "\nMood: premium, emotional, timeless, gift-worthy, suitable for framed wall art."
        )
        
        # Constraints
        prompt_parts.append(
            "\nAvoid cartoonish output, missing pets, extra pets, distorted anatomy, unreadable text, "
            "or low-quality print appearance."
        )
        
        return " ".join(prompt_parts)
    
    @staticmethod
    def get_style_description(style: ArtworkStyle) -> str:
        """Get a detailed description for the style (for logging/debugging)"""
        style_descriptions = {
            ArtworkStyle.BLACK_WHITE: "High-contrast black and white sketch with optional color accents",
            ArtworkStyle.PALETTE_KNIFE: "Thick, textured oil painting effect with bold strokes",
            ArtworkStyle.WATERCOLOR: "Soft, flowing watercolor illustration with gentle colors",
            ArtworkStyle.POST_IMPRESSIONISM: "Bold colors and distinctive brush strokes",
            ArtworkStyle.NEO_EXPRESSIONISM: "Raw, emotional, expressive modern art style",
            ArtworkStyle.ABSTRACT: "Abstract interpretation with shapes and colors",
            ArtworkStyle.POP_ART: "Bold, vibrant pop art style with strong colors"
        }
        return style_descriptions.get(style, "Custom artwork style")
