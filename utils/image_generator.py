"""
AI Image Generator for Quiz Platform

Uses Pollinations.ai - a free AI image generation API (no API key required)
Images are stored in static/images/generated/
"""

import os
import hashlib
import urllib.request
import urllib.parse
import time
import logging
from pathlib import Path

logger = logging.getLogger(__name__)


class ImageGenerator:
    """Generates educational images for quiz questions."""

    # Base URL for Pollinations.ai
    BASE_URL = "https://image.pollinations.ai/prompt/"

    # Directory for storing generated images
    IMAGE_DIR = Path(__file__).parent.parent / "static" / "images" / "generated"

    # Image settings
    DEFAULT_WIDTH = 512
    DEFAULT_HEIGHT = 512

    # Timeout and retry settings
    REQUEST_TIMEOUT = 120  # 2 minutes timeout
    MAX_RETRIES = 2
    RETRY_DELAY = 3  # seconds between retries

    @classmethod
    def ensure_directory(cls):
        """Ensure the image directory exists."""
        cls.IMAGE_DIR.mkdir(parents=True, exist_ok=True)

    @classmethod
    def generate_filename(cls, prompt: str) -> str:
        """Generate a unique filename based on the prompt."""
        # Create hash of prompt for unique filename
        prompt_hash = hashlib.md5(prompt.encode()).hexdigest()[:12]
        timestamp = int(time.time())
        return f"quiz_img_{prompt_hash}_{timestamp}.jpg"

    @classmethod
    def build_prompt(cls, topic: str, question: str = None, style: str = "educational") -> str:
        """
        Build an optimized prompt for educational image generation.

        Args:
            topic: The main topic/subject
            question: Optional question text for context
            style: Image style (educational, diagram, realistic, cartoon)
        """
        style_modifiers = {
            "educational": "educational illustration, clear, simple, suitable for learning",
            "diagram": "labeled diagram, infographic style, clear annotations",
            "realistic": "realistic photograph, high quality, educational",
            "cartoon": "cartoon style illustration, colorful, kid-friendly, educational",
            "historical": "historical illustration, vintage style, educational",
            "scientific": "scientific diagram, detailed, labeled, educational"
        }

        modifier = style_modifiers.get(style, style_modifiers["educational"])

        if question:
            prompt = f"{topic}: {question}, {modifier}, no text overlay"
        else:
            prompt = f"{topic}, {modifier}, no text overlay"

        return prompt

    @classmethod
    def generate_image(cls, prompt: str, width: int = None, height: int = None,
                       save: bool = True) -> dict:
        """
        Generate an image using Pollinations.ai.

        Args:
            prompt: The image generation prompt
            width: Image width (default 512)
            height: Image height (default 512)
            save: Whether to save the image locally

        Returns:
            Dictionary with image URL and local path
        """
        cls.ensure_directory()

        width = width or cls.DEFAULT_WIDTH
        height = height or cls.DEFAULT_HEIGHT

        # URL encode the prompt
        encoded_prompt = urllib.parse.quote(prompt)

        # Build the full URL with parameters
        image_url = f"{cls.BASE_URL}{encoded_prompt}?width={width}&height={height}&nologo=true"

        result = {
            "prompt": prompt,
            "url": image_url,
            "local_path": None,
            "web_path": None,
            "success": False,
            "error": None
        }

        if save:
            filename = cls.generate_filename(prompt)
            local_path = cls.IMAGE_DIR / filename

            # Retry logic for reliability
            for attempt in range(cls.MAX_RETRIES + 1):
                try:
                    # Download the image with extended timeout
                    headers = {
                        'User-Agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) QuizPlatform/1.0'
                    }
                    request = urllib.request.Request(image_url, headers=headers)

                    with urllib.request.urlopen(request, timeout=cls.REQUEST_TIMEOUT) as response:
                        image_data = response.read()

                        # Verify we got actual image data (not error page)
                        if len(image_data) > 1000:  # Images should be more than 1KB
                            with open(local_path, 'wb') as f:
                                f.write(image_data)

                            result["local_path"] = str(local_path)
                            result["web_path"] = f"/static/images/generated/{filename}"
                            result["success"] = True
                            logger.debug(f"Image generated successfully: {filename}")
                            break
                        else:
                            result["error"] = "Generated image too small, may have failed"
                            if attempt < cls.MAX_RETRIES:
                                logger.debug(f"Image too small, retrying ({attempt + 1}/{cls.MAX_RETRIES})")
                                time.sleep(cls.RETRY_DELAY)

                except urllib.error.URLError as e:
                    error_msg = str(e.reason) if hasattr(e, 'reason') else str(e)
                    result["error"] = f"Network error: {error_msg}"
                    if attempt < cls.MAX_RETRIES:
                        logger.debug(f"Network error, retrying ({attempt + 1}/{cls.MAX_RETRIES}): {error_msg}")
                        time.sleep(cls.RETRY_DELAY)
                except TimeoutError:
                    result["error"] = "Image generation timed out - try using Reference Images instead"
                    if attempt < cls.MAX_RETRIES:
                        logger.debug(f"Timeout, retrying ({attempt + 1}/{cls.MAX_RETRIES})")
                        time.sleep(cls.RETRY_DELAY)
                except Exception as e:
                    result["error"] = f"Error generating image: {str(e)}"
                    logger.warning(f"Image generation error: {e}")
                    if attempt < cls.MAX_RETRIES:
                        time.sleep(cls.RETRY_DELAY)

            # If all retries failed, suggest using reference images
            if not result["success"] and result["error"]:
                result["error"] += " (Tip: Use 'Reference Images' option for faster, reliable images)"

        else:
            # Just return the URL without downloading
            result["success"] = True

        return result

    @classmethod
    def generate_for_question(cls, question_content: dict, topic: str = None) -> dict:
        """
        Generate an image for a quiz question.

        Args:
            question_content: The question content dictionary
            topic: Optional topic override

        Returns:
            Dictionary with image generation result
        """
        # Get the image prompt from the question, or build one
        image_prompt = question_content.get('image_prompt', '')

        if not image_prompt:
            # Build prompt from question text
            question_text = question_content.get('question', '')
            topic = topic or 'educational topic'
            image_prompt = cls.build_prompt(topic, question_text)

        # Enhance the prompt for better educational images
        enhanced_prompt = f"{image_prompt}, high quality, clear, educational illustration"

        return cls.generate_image(enhanced_prompt)

    @classmethod
    def generate_batch(cls, prompts: list, delay: float = 1.0) -> list:
        """
        Generate multiple images with a delay between requests.

        Args:
            prompts: List of prompts to generate
            delay: Seconds to wait between requests (be nice to the API)

        Returns:
            List of generation results
        """
        results = []

        for i, prompt in enumerate(prompts):
            result = cls.generate_image(prompt)
            results.append(result)

            # Add delay between requests (except for the last one)
            if i < len(prompts) - 1:
                time.sleep(delay)

        return results

    @classmethod
    def cleanup_old_images(cls, max_age_days: int = 7) -> int:
        """
        Remove images older than max_age_days.

        Returns:
            Number of files removed
        """
        cls.ensure_directory()
        removed = 0
        current_time = time.time()
        max_age_seconds = max_age_days * 24 * 60 * 60

        for file in cls.IMAGE_DIR.glob("quiz_img_*.jpg"):
            file_age = current_time - file.stat().st_mtime
            if file_age > max_age_seconds:
                file.unlink()
                removed += 1

        return removed


# Convenience function for quick image generation
def generate_quiz_image(topic: str, question: str = None, style: str = "educational") -> dict:
    """
    Quick function to generate an educational image.

    Args:
        topic: The main topic
        question: Optional question text
        style: Image style

    Returns:
        Dictionary with image URL and paths
    """
    prompt = ImageGenerator.build_prompt(topic, question, style)
    return ImageGenerator.generate_image(prompt)
