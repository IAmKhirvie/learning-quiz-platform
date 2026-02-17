"""
Rate limiting utilities for the Learning Quiz Platform.
Provides simple in-memory rate limiting with sliding window algorithm.
"""

import time
from functools import wraps
from collections import defaultdict
from threading import Lock
from flask import request, jsonify, current_app
import logging

logger = logging.getLogger(__name__)


class RateLimiter:
    """
    Simple in-memory rate limiter using sliding window algorithm.

    For production, consider using Redis-based rate limiting for
    distributed deployments.
    """

    def __init__(self):
        # Store: {key: [(timestamp, count), ...]}
        self.requests = defaultdict(list)
        self.lock = Lock()
        # Cleanup old entries every N requests
        self._cleanup_counter = 0
        self._cleanup_threshold = 100

    def _get_client_key(self, prefix=''):
        """Get unique key for the client (IP + user ID if authenticated)."""
        from flask_login import current_user

        ip = request.environ.get('HTTP_X_FORWARDED_FOR', request.remote_addr)
        if ip:
            ip = ip.split(',')[0].strip()

        user_id = ''
        if current_user and hasattr(current_user, 'is_authenticated') and current_user.is_authenticated:
            user_id = str(current_user.id)

        return f"{prefix}:{ip}:{user_id}"

    def _cleanup_old_entries(self, window_seconds):
        """Remove entries older than the window."""
        self._cleanup_counter += 1
        if self._cleanup_counter < self._cleanup_threshold:
            return

        self._cleanup_counter = 0
        now = time.time()
        cutoff = now - window_seconds

        with self.lock:
            keys_to_delete = []
            for key, timestamps in self.requests.items():
                self.requests[key] = [ts for ts in timestamps if ts > cutoff]
                if not self.requests[key]:
                    keys_to_delete.append(key)

            for key in keys_to_delete:
                del self.requests[key]

    def is_rate_limited(self, key, max_requests, window_seconds):
        """
        Check if a key is rate limited.

        Args:
            key: Unique identifier for the rate limit bucket
            max_requests: Maximum requests allowed in the window
            window_seconds: Time window in seconds

        Returns:
            (is_limited: bool, remaining: int, reset_time: float)
        """
        now = time.time()
        cutoff = now - window_seconds

        with self.lock:
            # Filter out old requests
            self.requests[key] = [ts for ts in self.requests[key] if ts > cutoff]

            current_count = len(self.requests[key])

            if current_count >= max_requests:
                # Calculate when the oldest request expires
                oldest = min(self.requests[key]) if self.requests[key] else now
                reset_time = oldest + window_seconds
                return True, 0, reset_time

            # Add this request
            self.requests[key].append(now)
            remaining = max_requests - current_count - 1

            # Cleanup periodically
            self._cleanup_old_entries(window_seconds)

            return False, remaining, now + window_seconds

    def check(self, prefix, max_requests, window_seconds):
        """
        Check rate limit for current request.

        Returns:
            (is_limited: bool, remaining: int, reset_time: float)
        """
        key = self._get_client_key(prefix)
        return self.is_rate_limited(key, max_requests, window_seconds)


# Global rate limiter instance
_rate_limiter = RateLimiter()


def rate_limit(max_requests=60, window_seconds=60, prefix='default',
               error_message='Rate limit exceeded. Please try again later.'):
    """
    Decorator to apply rate limiting to a route.

    Args:
        max_requests: Maximum requests allowed in the window
        window_seconds: Time window in seconds
        prefix: Prefix for the rate limit bucket (use different prefixes for different endpoints)
        error_message: Custom error message when rate limited

    Example:
        @app.route('/api/data')
        @rate_limit(max_requests=100, window_seconds=60, prefix='api_data')
        def get_data():
            return jsonify({'data': 'value'})
    """
    def decorator(f):
        @wraps(f)
        def decorated_function(*args, **kwargs):
            # Skip rate limiting in testing mode
            if current_app.config.get('TESTING'):
                return f(*args, **kwargs)

            # Skip if rate limiting is disabled
            if not current_app.config.get('RATE_LIMIT_ENABLED', True):
                return f(*args, **kwargs)

            is_limited, remaining, reset_time = _rate_limiter.check(
                prefix, max_requests, window_seconds
            )

            if is_limited:
                logger.warning(f"Rate limit exceeded for {prefix}: {_rate_limiter._get_client_key(prefix)}")
                response = jsonify({
                    'error': 'rate_limit_exceeded',
                    'message': error_message,
                    'retry_after': int(reset_time - time.time())
                })
                response.status_code = 429
                response.headers['Retry-After'] = str(int(reset_time - time.time()))
                response.headers['X-RateLimit-Limit'] = str(max_requests)
                response.headers['X-RateLimit-Remaining'] = '0'
                response.headers['X-RateLimit-Reset'] = str(int(reset_time))
                return response

            # Execute the function
            response = f(*args, **kwargs)

            # Add rate limit headers to successful responses
            if hasattr(response, 'headers'):
                response.headers['X-RateLimit-Limit'] = str(max_requests)
                response.headers['X-RateLimit-Remaining'] = str(remaining)
                response.headers['X-RateLimit-Reset'] = str(int(reset_time))

            return response

        return decorated_function
    return decorator


# Pre-configured rate limiters for common use cases
def api_rate_limit(f):
    """Standard API rate limit: 60 requests per minute."""
    return rate_limit(max_requests=60, window_seconds=60, prefix='api')(f)


def strict_rate_limit(f):
    """Strict rate limit for sensitive operations: 10 requests per minute."""
    return rate_limit(max_requests=10, window_seconds=60, prefix='strict')(f)


def login_rate_limit(f):
    """Login rate limit: 5 attempts per minute."""
    return rate_limit(
        max_requests=5,
        window_seconds=60,
        prefix='login',
        error_message='Too many login attempts. Please wait a minute before trying again.'
    )(f)


def quiz_submit_rate_limit(f):
    """Quiz submission rate limit: 30 submissions per minute."""
    return rate_limit(
        max_requests=30,
        window_seconds=60,
        prefix='quiz_submit',
        error_message='Submitting answers too quickly. Please slow down.'
    )(f)


def hint_rate_limit(f):
    """Hint request rate limit: 20 hints per minute."""
    return rate_limit(
        max_requests=20,
        window_seconds=60,
        prefix='hint',
        error_message='Too many hint requests. Please think about the question first.'
    )(f)


def ai_generation_rate_limit(f):
    """AI generation rate limit: 5 requests per minute (expensive operation)."""
    return rate_limit(
        max_requests=5,
        window_seconds=60,
        prefix='ai_generate',
        error_message='AI generation is rate limited. Please wait before generating more content.'
    )(f)


def image_generation_rate_limit(f):
    """Image generation rate limit: 10 requests per minute."""
    return rate_limit(
        max_requests=10,
        window_seconds=60,
        prefix='image_generate',
        error_message='Image generation is rate limited. Please wait before generating more images.'
    )(f)


class RateLimitConfig:
    """Configuration class for rate limiting."""

    # Default rate limits (can be overridden via config)
    DEFAULTS = {
        'api': {'max_requests': 60, 'window_seconds': 60},
        'login': {'max_requests': 5, 'window_seconds': 60},
        'quiz_submit': {'max_requests': 30, 'window_seconds': 60},
        'hint': {'max_requests': 20, 'window_seconds': 60},
        'ai_generate': {'max_requests': 5, 'window_seconds': 60},
        'image_generate': {'max_requests': 10, 'window_seconds': 60},
    }

    @classmethod
    def get_limit(cls, name):
        """Get rate limit configuration by name."""
        from flask import current_app

        # Check if custom config exists
        custom_config = current_app.config.get('RATE_LIMITS', {})
        if name in custom_config:
            return custom_config[name]

        return cls.DEFAULTS.get(name, cls.DEFAULTS['api'])
