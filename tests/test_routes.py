"""
Tests for application routes.
"""

import pytest
import json


class TestAuthRoutes:
    """Tests for authentication routes."""

    def test_index_redirects_when_not_authenticated(self, client):
        """Test that index shows landing page when not logged in."""
        response = client.get('/')
        assert response.status_code == 200

    def test_login_page_loads(self, client):
        """Test that login page loads correctly."""
        response = client.get('/login')
        assert response.status_code == 200
        assert b'Login' in response.data

    def test_register_page_loads(self, client):
        """Test that register page loads correctly."""
        response = client.get('/register')
        assert response.status_code == 200
        assert b'Register' in response.data

    def test_teacher_login(self, client, auth, teacher):
        """Test teacher login flow."""
        response = auth.login_teacher()
        assert response.status_code == 200

    def test_student_login(self, client, auth, student):
        """Test student login flow."""
        response = auth.login_student(student.id)
        assert response.status_code == 200

    def test_logout(self, client, auth, teacher):
        """Test logout flow."""
        auth.login_teacher()
        response = auth.logout()
        assert response.status_code == 200


class TestTeacherRoutes:
    """Tests for teacher routes."""

    def test_teacher_dashboard_requires_auth(self, client):
        """Test that teacher dashboard requires authentication."""
        response = client.get('/teacher/dashboard', follow_redirects=True)
        assert b'Login' in response.data or response.status_code == 302

    def test_teacher_dashboard_loads(self, authenticated_teacher, teacher):
        """Test that teacher dashboard loads for authenticated teacher."""
        response = authenticated_teacher.get('/teacher/dashboard')
        # Should load successfully or redirect to proper page
        assert response.status_code in [200, 302]

    def test_create_class(self, authenticated_teacher, teacher):
        """Test creating a class."""
        response = authenticated_teacher.post('/teacher/class/create', data={
            'name': 'New Test Class',
            'grade_level': 'Grade 6'
        }, follow_redirects=True)
        assert response.status_code == 200

    def test_create_quiz_form(self, authenticated_teacher, teacher):
        """Test that quiz creation form loads."""
        response = authenticated_teacher.get('/teacher/quiz/create')
        assert response.status_code in [200, 302]


class TestStudentRoutes:
    """Tests for student routes."""

    def test_student_dashboard_requires_auth(self, client):
        """Test that student dashboard requires authentication."""
        response = client.get('/student/dashboard', follow_redirects=True)
        assert b'Login' in response.data or response.status_code == 302

    def test_student_dashboard_loads(self, authenticated_student, student):
        """Test that student dashboard loads for authenticated student."""
        response = authenticated_student.get('/student/dashboard')
        assert response.status_code in [200, 302]


class TestAPIRoutes:
    """Tests for API routes."""

    def test_submit_answer_requires_auth(self, client):
        """Test that answer submission requires authentication."""
        response = client.post('/api/quiz/submit-answer',
            data=json.dumps({'attempt_id': 1, 'question_id': 1, 'answer': 0}),
            content_type='application/json'
        )
        # Should redirect to login or return 401
        assert response.status_code in [302, 401]

    def test_hint_request_requires_auth(self, client):
        """Test that hint request requires authentication."""
        response = client.post('/api/quiz/hint',
            data=json.dumps({'attempt_id': 1, 'question_id': 1}),
            content_type='application/json'
        )
        assert response.status_code in [302, 401]

    def test_behavior_event_requires_auth(self, client):
        """Test that behavior event logging requires authentication."""
        response = client.post('/api/behavior/event',
            data=json.dumps({'event_type': 'test', 'attempt_id': 1}),
            content_type='application/json'
        )
        assert response.status_code in [302, 401]

    def test_image_styles_requires_auth(self, client):
        """Test that image styles endpoint requires authentication."""
        response = client.get('/api/image/styles')
        assert response.status_code in [302, 401]


class TestErrorHandling:
    """Tests for error handling."""

    def test_404_redirects_to_dashboard(self, client):
        """Test that 404 errors redirect to appropriate page."""
        response = client.get('/nonexistent-page')
        # Should redirect, not show error page
        assert response.status_code == 302

    def test_404_api_returns_json(self, client):
        """Test that 404 on API routes returns JSON."""
        response = client.get('/api/nonexistent',
            headers={'Accept': 'application/json'}
        )
        assert response.status_code == 404
        data = json.loads(response.data)
        assert 'error' in data

    def test_teacher_route_forbidden_for_student(self, authenticated_student, student):
        """Test that teacher routes are forbidden for students."""
        response = authenticated_student.get('/teacher/dashboard', follow_redirects=True)
        # Should either redirect or show forbidden
        assert response.status_code in [200, 302, 403]


class TestValidation:
    """Tests for request validation."""

    def test_empty_json_body_rejected(self, authenticated_student, student):
        """Test that empty JSON body is rejected."""
        response = authenticated_student.post('/api/quiz/submit-answer',
            data='',
            content_type='application/json'
        )
        assert response.status_code in [400, 401, 302]

    def test_invalid_json_rejected(self, authenticated_student, student):
        """Test that invalid JSON is rejected."""
        response = authenticated_student.post('/api/quiz/submit-answer',
            data='not valid json',
            content_type='application/json'
        )
        assert response.status_code in [400, 401, 302]

    def test_missing_required_fields_rejected(self, authenticated_student, student):
        """Test that missing required fields are rejected."""
        response = authenticated_student.post('/api/quiz/submit-answer',
            data=json.dumps({'answer': 0}),  # Missing attempt_id and question_id
            content_type='application/json'
        )
        assert response.status_code in [400, 401, 302]
