"""
Tests for validation utilities.
"""

import pytest
import sys
import os

# Add parent directory to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from utils.validators import (
    Schema, sanitize_string, sanitize_html, validate_email,
    ValidationError
)


class TestSchema:
    """Tests for Schema validation."""

    def test_required_field_missing(self):
        """Test that missing required fields are caught."""
        schema = Schema({
            'name': {'type': str, 'required': True}
        })
        cleaned, errors = schema.validate({})
        assert len(errors) == 1
        assert errors[0]['field'] == 'name'

    def test_required_field_present(self):
        """Test that required fields pass when present."""
        schema = Schema({
            'name': {'type': str, 'required': True}
        })
        cleaned, errors = schema.validate({'name': 'Test'})
        assert len(errors) == 0
        assert cleaned['name'] == 'Test'

    def test_string_min_length(self):
        """Test string minimum length validation."""
        schema = Schema({
            'name': {'type': str, 'required': True, 'min': 3}
        })
        cleaned, errors = schema.validate({'name': 'AB'})
        assert len(errors) == 1

        cleaned, errors = schema.validate({'name': 'ABC'})
        assert len(errors) == 0

    def test_string_max_length(self):
        """Test string maximum length validation."""
        schema = Schema({
            'name': {'type': str, 'required': True, 'max': 5}
        })
        cleaned, errors = schema.validate({'name': 'ABCDEF'})
        assert len(errors) == 1

        cleaned, errors = schema.validate({'name': 'ABCDE'})
        assert len(errors) == 0

    def test_integer_validation(self):
        """Test integer type validation."""
        schema = Schema({
            'age': {'type': int, 'required': True}
        })
        cleaned, errors = schema.validate({'age': '25'})
        assert len(errors) == 0
        assert cleaned['age'] == 25

    def test_integer_min_max(self):
        """Test integer min/max validation."""
        schema = Schema({
            'score': {'type': int, 'required': True, 'min': 0, 'max': 100}
        })
        cleaned, errors = schema.validate({'score': -1})
        assert len(errors) == 1

        cleaned, errors = schema.validate({'score': 101})
        assert len(errors) == 1

        cleaned, errors = schema.validate({'score': 50})
        assert len(errors) == 0

    def test_float_validation(self):
        """Test float type validation."""
        schema = Schema({
            'rating': {'type': float, 'required': True}
        })
        cleaned, errors = schema.validate({'rating': '4.5'})
        assert len(errors) == 0
        assert cleaned['rating'] == 4.5

    def test_boolean_validation(self):
        """Test boolean type validation."""
        schema = Schema({
            'active': {'type': bool, 'required': True}
        })
        cleaned, errors = schema.validate({'active': 'true'})
        assert len(errors) == 0
        assert cleaned['active'] is True

        cleaned, errors = schema.validate({'active': 'false'})
        assert len(errors) == 0
        assert cleaned['active'] is False

        cleaned, errors = schema.validate({'active': '1'})
        assert len(errors) == 0
        assert cleaned['active'] is True

    def test_list_validation(self):
        """Test list type validation."""
        schema = Schema({
            'items': {'type': list, 'required': True, 'min': 1, 'max': 5}
        })
        cleaned, errors = schema.validate({'items': []})
        assert len(errors) == 1

        cleaned, errors = schema.validate({'items': [1, 2, 3, 4, 5, 6]})
        assert len(errors) == 1

        cleaned, errors = schema.validate({'items': [1, 2, 3]})
        assert len(errors) == 0

    def test_choices_validation(self):
        """Test choices validation."""
        schema = Schema({
            'color': {'type': str, 'required': True, 'choices': ['red', 'green', 'blue']}
        })
        cleaned, errors = schema.validate({'color': 'yellow'})
        assert len(errors) == 1

        cleaned, errors = schema.validate({'color': 'red'})
        assert len(errors) == 0

    def test_default_value(self):
        """Test default value assignment."""
        schema = Schema({
            'count': {'type': int, 'required': False, 'default': 10}
        })
        cleaned, errors = schema.validate({})
        assert len(errors) == 0
        assert cleaned['count'] == 10

    def test_sanitize_string(self):
        """Test string sanitization."""
        schema = Schema({
            'text': {'type': str, 'required': True, 'sanitize': True}
        })
        cleaned, errors = schema.validate({'text': '  hello world  '})
        assert len(errors) == 0
        assert cleaned['text'] == 'hello world'


class TestSanitizeString:
    """Tests for sanitize_string function."""

    def test_strips_whitespace(self):
        """Test that whitespace is stripped."""
        assert sanitize_string('  hello  ') == 'hello'

    def test_limits_length(self):
        """Test that length is limited."""
        long_string = 'a' * 20000
        result = sanitize_string(long_string, max_length=100)
        assert len(result) == 100

    def test_handles_non_string(self):
        """Test that non-strings are converted."""
        assert sanitize_string(123) == '123'


class TestSanitizeHtml:
    """Tests for sanitize_html function."""

    def test_removes_script_tags(self):
        """Test that script tags are removed."""
        html = '<script>alert("xss")</script>Hello'
        result = sanitize_html(html)
        assert '<script>' not in result
        assert 'Hello' in result

    def test_removes_event_handlers(self):
        """Test that event handlers are removed."""
        html = '<img src="x" onerror="alert(1)">'
        result = sanitize_html(html)
        assert 'onerror' not in result

    def test_removes_javascript_urls(self):
        """Test that javascript: URLs are removed."""
        html = '<a href="javascript:alert(1)">Click</a>'
        result = sanitize_html(html)
        assert 'javascript:' not in result


class TestValidateEmail:
    """Tests for validate_email function."""

    def test_valid_emails(self):
        """Test that valid emails pass."""
        assert validate_email('user@example.com') is True
        assert validate_email('user.name@example.co.uk') is True
        assert validate_email('user+tag@example.com') is True

    def test_invalid_emails(self):
        """Test that invalid emails fail."""
        assert validate_email('invalid') is False
        assert validate_email('invalid@') is False
        assert validate_email('@example.com') is False
        assert validate_email('user@.com') is False
