"""
Request validation utilities for the Learning Quiz Platform.
Provides schema validation, sanitization, and common validators.
"""

import re
import json
from functools import wraps
from flask import request, jsonify
import logging

logger = logging.getLogger(__name__)


class ValidationError(Exception):
    """Custom validation error with field information."""
    def __init__(self, message, field=None, errors=None):
        self.message = message
        self.field = field
        self.errors = errors or []
        super().__init__(self.message)


class Schema:
    """Simple schema validation class."""

    def __init__(self, fields):
        """
        Initialize schema with field definitions.

        fields: dict of field_name -> field_config
        field_config: {
            'type': str|int|float|bool|list|dict,
            'required': bool,
            'min': number (for int/float) or min length (for str/list),
            'max': number (for int/float) or max length (for str/list),
            'pattern': regex pattern (for str),
            'choices': list of valid values,
            'default': default value if not provided,
            'items': Schema for list items,
            'sanitize': bool (strip and escape strings)
        }
        """
        self.fields = fields

    def validate(self, data):
        """Validate data against schema. Returns (cleaned_data, errors)."""
        if data is None:
            data = {}

        cleaned = {}
        errors = []

        for field_name, config in self.fields.items():
            value = data.get(field_name)
            field_type = config.get('type', str)
            required = config.get('required', False)
            default = config.get('default')

            # Handle missing values
            if value is None or value == '':
                if required:
                    errors.append({'field': field_name, 'message': f'{field_name} is required'})
                    continue
                elif default is not None:
                    cleaned[field_name] = default
                continue

            # Type validation and conversion
            try:
                if field_type == str:
                    value = str(value)
                    if config.get('sanitize', True):
                        value = sanitize_string(value)

                    # Length validation
                    min_len = config.get('min')
                    max_len = config.get('max')
                    if min_len and len(value) < min_len:
                        errors.append({'field': field_name, 'message': f'{field_name} must be at least {min_len} characters'})
                        continue
                    if max_len and len(value) > max_len:
                        errors.append({'field': field_name, 'message': f'{field_name} must be at most {max_len} characters'})
                        continue

                    # Pattern validation
                    pattern = config.get('pattern')
                    if pattern and not re.match(pattern, value):
                        errors.append({'field': field_name, 'message': f'{field_name} has invalid format'})
                        continue

                elif field_type == int:
                    value = int(value)
                    min_val = config.get('min')
                    max_val = config.get('max')
                    if min_val is not None and value < min_val:
                        errors.append({'field': field_name, 'message': f'{field_name} must be at least {min_val}'})
                        continue
                    if max_val is not None and value > max_val:
                        errors.append({'field': field_name, 'message': f'{field_name} must be at most {max_val}'})
                        continue

                elif field_type == float:
                    value = float(value)
                    min_val = config.get('min')
                    max_val = config.get('max')
                    if min_val is not None and value < min_val:
                        errors.append({'field': field_name, 'message': f'{field_name} must be at least {min_val}'})
                        continue
                    if max_val is not None and value > max_val:
                        errors.append({'field': field_name, 'message': f'{field_name} must be at most {max_val}'})
                        continue

                elif field_type == bool:
                    if isinstance(value, bool):
                        pass
                    elif isinstance(value, str):
                        value = value.lower() in ('true', '1', 'yes', 'on')
                    else:
                        value = bool(value)

                elif field_type == list:
                    if not isinstance(value, list):
                        errors.append({'field': field_name, 'message': f'{field_name} must be a list'})
                        continue
                    min_len = config.get('min')
                    max_len = config.get('max')
                    if min_len and len(value) < min_len:
                        errors.append({'field': field_name, 'message': f'{field_name} must have at least {min_len} items'})
                        continue
                    if max_len and len(value) > max_len:
                        errors.append({'field': field_name, 'message': f'{field_name} must have at most {max_len} items'})
                        continue

                elif field_type == dict:
                    if not isinstance(value, dict):
                        errors.append({'field': field_name, 'message': f'{field_name} must be an object'})
                        continue

                # Choices validation
                choices = config.get('choices')
                if choices and value not in choices:
                    errors.append({'field': field_name, 'message': f'{field_name} must be one of: {", ".join(map(str, choices))}'})
                    continue

                cleaned[field_name] = value

            except (ValueError, TypeError) as e:
                errors.append({'field': field_name, 'message': f'{field_name} has invalid type, expected {field_type.__name__}'})

        return cleaned, errors


def sanitize_string(value, max_length=10000):
    """Sanitize a string value by stripping whitespace and limiting length."""
    if not isinstance(value, str):
        return str(value)

    # Strip whitespace
    value = value.strip()

    # Limit length
    if len(value) > max_length:
        value = value[:max_length]

    return value


def sanitize_html(value):
    """Remove potentially dangerous HTML tags while keeping safe content."""
    if not isinstance(value, str):
        return str(value)

    # Remove script tags and their content
    value = re.sub(r'<script[^>]*>.*?</script>', '', value, flags=re.IGNORECASE | re.DOTALL)

    # Remove on* event handlers
    value = re.sub(r'\s+on\w+\s*=\s*["\'][^"\']*["\']', '', value, flags=re.IGNORECASE)

    # Remove javascript: URLs
    value = re.sub(r'javascript:', '', value, flags=re.IGNORECASE)

    return value


def validate_email(email):
    """Validate email format."""
    pattern = r'^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$'
    return bool(re.match(pattern, email))


def validate_json_request(schema):
    """Decorator to validate JSON request body against a schema."""
    def decorator(f):
        @wraps(f)
        def decorated_function(*args, **kwargs):
            try:
                data = request.get_json()
                if data is None:
                    return jsonify({
                        'error': 'Invalid JSON',
                        'message': 'Request body must be valid JSON'
                    }), 400

                cleaned, errors = schema.validate(data)

                if errors:
                    return jsonify({
                        'error': 'Validation failed',
                        'errors': errors
                    }), 400

                # Attach cleaned data to request
                request.validated_data = cleaned
                return f(*args, **kwargs)

            except Exception as e:
                logger.error(f"Validation error: {e}")
                return jsonify({
                    'error': 'Validation error',
                    'message': str(e)
                }), 400

        return decorated_function
    return decorator


def validate_form_request(schema):
    """Decorator to validate form request against a schema."""
    def decorator(f):
        @wraps(f)
        def decorated_function(*args, **kwargs):
            try:
                data = request.form.to_dict()
                cleaned, errors = schema.validate(data)

                if errors:
                    from flask import flash
                    for error in errors:
                        flash(error['message'], 'error')
                    return None  # Caller should handle redirect

                request.validated_data = cleaned
                return f(*args, **kwargs)

            except Exception as e:
                logger.error(f"Form validation error: {e}")
                from flask import flash
                flash('Form validation error', 'error')
                return None

        return decorated_function
    return decorator


# Common schemas for reuse
QUIZ_SUBMIT_SCHEMA = Schema({
    'attempt_id': {'type': int, 'required': True, 'min': 1},
    'question_id': {'type': int, 'required': True, 'min': 1},
    'answer': {'type': str, 'required': False},  # Can be various types
    'time_spent': {'type': float, 'required': False, 'min': 0, 'max': 3600, 'default': 0}
})

QUIZ_COMPLETE_SCHEMA = Schema({
    'attempt_id': {'type': int, 'required': True, 'min': 1}
})

HINT_REQUEST_SCHEMA = Schema({
    'attempt_id': {'type': int, 'required': True, 'min': 1},
    'question_id': {'type': int, 'required': True, 'min': 1}
})

BEHAVIOR_EVENT_SCHEMA = Schema({
    'event_type': {'type': str, 'required': True, 'max': 30},
    'attempt_id': {'type': int, 'required': False, 'min': 1},
    'question_id': {'type': int, 'required': False, 'min': 1},
    'event_data': {'type': dict, 'required': False, 'default': {}}
})

AI_GENERATE_SCHEMA = Schema({
    'topic': {'type': str, 'required': True, 'min': 2, 'max': 200},
    'num_questions': {'type': int, 'required': False, 'min': 1, 'max': 10, 'default': 5},
    'question_types': {'type': list, 'required': False, 'default': ['multiple_choice']},
    'difficulty': {'type': int, 'required': False, 'min': 1, 'max': 5, 'default': 3},
    'concepts': {'type': list, 'required': False, 'default': []},
    'use_reference_images': {'type': bool, 'required': False, 'default': False}
})

IMAGE_GENERATE_SCHEMA = Schema({
    'prompt': {'type': str, 'required': False, 'max': 1000},
    'topic': {'type': str, 'required': False, 'max': 200},
    'question': {'type': str, 'required': False, 'max': 500},
    'style': {'type': str, 'required': False, 'choices': ['educational', 'diagram', 'realistic', 'cartoon', 'historical', 'scientific'], 'default': 'educational'}
})

QUESTION_SCHEMA = Schema({
    'question_type': {'type': str, 'required': True, 'choices': ['multiple_choice', 'true_false', 'fill_blank', 'matching', 'ordering', 'image_choice', 'image_label', 'image_hotspot', 'step_problem', 'short_answer']},
    'content': {'type': dict, 'required': True},
    'correct_answer': {'type': str, 'required': True},  # JSON encoded
    'points': {'type': float, 'required': False, 'min': 0, 'max': 100, 'default': 1},
    'difficulty_level': {'type': int, 'required': False, 'min': 1, 'max': 5, 'default': 3},
    'concept_tags': {'type': list, 'required': False, 'default': []},
    'hints': {'type': list, 'required': False, 'default': []},
    'misconceptions': {'type': list, 'required': False, 'default': []}
})
