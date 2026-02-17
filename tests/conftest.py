"""
Pytest configuration and fixtures for the Learning Quiz Platform tests.
"""

import pytest
import sys
import os

# Add parent directory to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app import app as flask_app
from models import db, User, Class, Quiz, Question, QuizAttempt, ClassEnrollment


@pytest.fixture(scope='session')
def app():
    """Create and configure a new app instance for each test session."""
    flask_app.config.update({
        'TESTING': True,
        'SQLALCHEMY_DATABASE_URI': 'sqlite:///:memory:',
        'WTF_CSRF_ENABLED': False,
        'SERVER_NAME': 'localhost',
        'RATE_LIMIT_ENABLED': False,
    })

    # Create the database and tables
    with flask_app.app_context():
        db.create_all()
        yield flask_app
        db.drop_all()


@pytest.fixture
def client(app):
    """Create a test client for the app."""
    return app.test_client()


@pytest.fixture
def runner(app):
    """Create a test CLI runner for the app."""
    return app.test_cli_runner()


@pytest.fixture
def db_session(app):
    """Create a new database session for a test."""
    with app.app_context():
        yield db.session
        db.session.rollback()


@pytest.fixture
def teacher(app, db_session):
    """Create a test teacher user."""
    with app.app_context():
        teacher = User(
            email='teacher@test.com',
            name='Test Teacher',
            role='teacher'
        )
        teacher.set_password('password123')
        db.session.add(teacher)
        db.session.commit()
        yield teacher


@pytest.fixture
def student(app, db_session):
    """Create a test student user."""
    with app.app_context():
        student = User(
            email='student@test.com',
            name='Test Student',
            role='student',
            student_id='STU-0001'
        )
        db.session.add(student)
        db.session.commit()
        yield student


@pytest.fixture
def test_class(app, db_session, teacher):
    """Create a test class."""
    with app.app_context():
        test_class = Class(
            name='Test Class',
            grade_level='Grade 5',
            teacher_id=teacher.id,
            join_code='TEST1234'
        )
        db.session.add(test_class)
        db.session.commit()
        yield test_class


@pytest.fixture
def enrolled_student(app, db_session, student, test_class):
    """Create a student enrolled in the test class."""
    with app.app_context():
        enrollment = ClassEnrollment(
            class_id=test_class.id,
            student_id=student.id
        )
        db.session.add(enrollment)
        db.session.commit()
        yield student


@pytest.fixture
def test_quiz(app, db_session, teacher, test_class):
    """Create a test quiz."""
    with app.app_context():
        quiz = Quiz(
            title='Test Quiz',
            description='A test quiz',
            teacher_id=teacher.id,
            class_id=test_class.id,
            quiz_type='standard',
            is_published=True
        )
        db.session.add(quiz)
        db.session.commit()
        yield quiz


@pytest.fixture
def test_question(app, db_session, test_quiz):
    """Create a test question."""
    import json
    with app.app_context():
        question = Question(
            quiz_id=test_quiz.id,
            question_type='multiple_choice',
            content=json.dumps({
                'question': 'What is 2 + 2?',
                'options': ['3', '4', '5', '6']
            }),
            correct_answer=json.dumps(1),
            points=1.0,
            difficulty_level=1
        )
        db.session.add(question)
        db.session.commit()
        yield question


@pytest.fixture
def authenticated_teacher(client, teacher):
    """Log in as a teacher and return the client."""
    with client.session_transaction() as sess:
        sess['_user_id'] = str(teacher.id)
        sess['_fresh'] = True
    return client


@pytest.fixture
def authenticated_student(client, student):
    """Log in as a student and return the client."""
    with client.session_transaction() as sess:
        sess['_user_id'] = str(student.id)
        sess['_fresh'] = True
    return client


class AuthActions:
    """Helper class for authentication actions in tests."""

    def __init__(self, client):
        self._client = client

    def login_teacher(self, email='teacher@test.com', password='password123'):
        return self._client.post(
            '/login',
            data={'login_type': 'teacher', 'email': email, 'password': password},
            follow_redirects=True
        )

    def login_student(self, student_id):
        return self._client.post(
            '/login',
            data={'login_type': 'student', 'student_id': student_id},
            follow_redirects=True
        )

    def logout(self):
        return self._client.get('/logout', follow_redirects=True)


@pytest.fixture
def auth(client):
    """Create an auth helper instance."""
    return AuthActions(client)
