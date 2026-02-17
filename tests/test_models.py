"""
Tests for database models.
"""

import pytest
from models import User, Class, Quiz, Question, QuizAttempt, ConceptMastery, AuditLog
import json


class TestUserModel:
    """Tests for the User model."""

    def test_create_teacher(self, app, db_session):
        """Test creating a teacher user."""
        with app.app_context():
            from models import db
            teacher = User(
                email='newteacher@test.com',
                name='New Teacher',
                role='teacher'
            )
            teacher.set_password('secure123')
            db.session.add(teacher)
            db.session.commit()

            assert teacher.id is not None
            assert teacher.is_teacher() is True
            assert teacher.is_student() is False
            assert teacher.check_password('secure123') is True
            assert teacher.check_password('wrong') is False

    def test_create_student(self, app, db_session):
        """Test creating a student user."""
        with app.app_context():
            from models import db
            student = User(
                email='newstudent@test.com',
                name='New Student',
                role='student',
                student_id='STU-0002'
            )
            db.session.add(student)
            db.session.commit()

            assert student.id is not None
            assert student.is_student() is True
            assert student.is_teacher() is False
            assert student.can_login_without_password() is True

    def test_generate_student_id(self, app, db_session):
        """Test student ID generation."""
        with app.app_context():
            student_id = User.generate_student_id()
            assert student_id.startswith('STU-')
            assert len(student_id) == 8  # STU-0001

    def test_soft_delete_user(self, app, db_session, student):
        """Test soft deleting a user."""
        with app.app_context():
            from models import db
            student = db.session.get(User, student.id)
            student.soft_delete(deleted_by_id=1)
            db.session.commit()

            assert student.is_deleted is True
            assert student.deleted_at is not None

    def test_restore_user(self, app, db_session, student):
        """Test restoring a soft-deleted user."""
        with app.app_context():
            from models import db
            student = db.session.get(User, student.id)
            student.soft_delete(deleted_by_id=1)
            db.session.commit()

            student.restore()
            db.session.commit()

            assert student.is_deleted is False
            assert student.deleted_at is None

    def test_display_name(self, app, db_session, student):
        """Test display name for students."""
        with app.app_context():
            from models import db
            student = db.session.get(User, student.id)
            display_name = student.get_display_name()
            assert student.student_id in display_name
            assert student.name in display_name


class TestClassModel:
    """Tests for the Class model."""

    def test_create_class(self, app, db_session, teacher):
        """Test creating a class."""
        with app.app_context():
            from models import db
            test_class = Class(
                name='Math 101',
                grade_level='Grade 5',
                teacher_id=teacher.id,
                join_code=Class.generate_join_code()
            )
            db.session.add(test_class)
            db.session.commit()

            assert test_class.id is not None
            assert len(test_class.join_code) == 8

    def test_generate_join_code(self, app, db_session):
        """Test join code generation."""
        with app.app_context():
            code1 = Class.generate_join_code()
            code2 = Class.generate_join_code()
            assert len(code1) == 8
            assert code1.isupper()
            assert code1 != code2  # Should be unique


class TestQuizModel:
    """Tests for the Quiz model."""

    def test_create_quiz(self, app, db_session, teacher, test_class):
        """Test creating a quiz."""
        with app.app_context():
            from models import db
            quiz = Quiz(
                title='Science Quiz',
                description='Test your science knowledge',
                teacher_id=teacher.id,
                class_id=test_class.id,
                quiz_type='standard',
                is_published=False
            )
            db.session.add(quiz)
            db.session.commit()

            assert quiz.id is not None
            assert quiz.is_published is False

    def test_quiz_soft_delete(self, app, db_session, test_quiz):
        """Test soft deleting a quiz."""
        with app.app_context():
            from models import db
            quiz = db.session.get(Quiz, test_quiz.id)
            quiz.soft_delete(deleted_by_id=1)
            db.session.commit()

            assert quiz.is_deleted is True


class TestQuestionModel:
    """Tests for the Question model."""

    def test_create_question(self, app, db_session, test_quiz):
        """Test creating a question."""
        with app.app_context():
            from models import db
            question = Question(
                quiz_id=test_quiz.id,
                question_type='true_false',
                content=json.dumps({'question': 'The sky is blue.'}),
                correct_answer=json.dumps(True),
                points=1.0
            )
            db.session.add(question)
            db.session.commit()

            assert question.id is not None
            assert question.get_correct_answer() is True

    def test_question_content_methods(self, app, db_session, test_question):
        """Test question content getter/setter methods."""
        with app.app_context():
            from models import db
            question = db.session.get(Question, test_question.id)

            content = question.get_content()
            assert 'question' in content
            assert 'options' in content

            new_content = {'question': 'Updated question', 'options': ['A', 'B']}
            question.set_content(new_content)

            assert question.get_content() == new_content

    def test_question_hints(self, app, db_session, test_question):
        """Test question hints getter/setter."""
        with app.app_context():
            from models import db
            question = db.session.get(Question, test_question.id)

            hints = ['Hint 1', 'Hint 2']
            question.set_hints(hints)

            assert question.get_hints() == hints


class TestConceptMastery:
    """Tests for the ConceptMastery model."""

    def test_update_mastery(self, app, db_session, student):
        """Test updating concept mastery."""
        with app.app_context():
            from models import db
            mastery = ConceptMastery(
                student_id=student.id,
                concept_tag='addition'
            )
            db.session.add(mastery)
            db.session.commit()

            # Correct answer
            mastery.update_mastery(True)
            assert mastery.correct_count == 1
            assert mastery.total_count == 1
            assert mastery.mastery_score == 1.0

            # Wrong answer
            mastery.update_mastery(False)
            assert mastery.correct_count == 1
            assert mastery.total_count == 2
            assert mastery.mastery_score == 0.5


class TestAuditLog:
    """Tests for the AuditLog model."""

    def test_create_audit_log(self, app, db_session, teacher):
        """Test creating an audit log entry."""
        with app.app_context():
            from models import db
            log = AuditLog.log(
                table_name='quizzes',
                record_id=1,
                action='create',
                user_id=teacher.id,
                user_name=teacher.name,
                changes={'title': {'old': None, 'new': 'New Quiz'}},
                ip_address='127.0.0.1'
            )
            db.session.commit()

            assert log.id is not None
            assert log.action == 'create'
            changes = log.get_changes()
            assert 'title' in changes
