"""
Database models for the Learning Quiz Platform.
Includes soft delete support, audit trail, and optimized indexes.
"""

from flask_sqlalchemy import SQLAlchemy
from flask_login import UserMixin
from werkzeug.security import generate_password_hash, check_password_hash
from datetime import datetime
import json
import secrets

db = SQLAlchemy()


# ==================== MIXINS ====================

class SoftDeleteMixin:
    """Mixin to add soft delete functionality to models."""
    deleted_at = db.Column(db.DateTime, nullable=True, index=True)
    deleted_by = db.Column(db.Integer, nullable=True)

    @property
    def is_deleted(self):
        return self.deleted_at is not None

    def soft_delete(self, deleted_by_id=None):
        """Mark the record as deleted without removing from database."""
        self.deleted_at = datetime.utcnow()
        self.deleted_by = deleted_by_id

    def restore(self):
        """Restore a soft-deleted record."""
        self.deleted_at = None
        self.deleted_by = None

    @classmethod
    def query_active(cls):
        """Query only non-deleted records."""
        return cls.query.filter(cls.deleted_at.is_(None))


class TimestampMixin:
    """Mixin to add created_at and updated_at timestamps."""
    created_at = db.Column(db.DateTime, default=datetime.utcnow, index=True)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


# ==================== AUDIT TRAIL ====================

class AuditLog(db.Model):
    """Audit trail for tracking changes to important records."""
    __tablename__ = 'audit_logs'

    id = db.Column(db.Integer, primary_key=True)
    table_name = db.Column(db.String(50), nullable=False, index=True)
    record_id = db.Column(db.Integer, nullable=False, index=True)
    action = db.Column(db.String(20), nullable=False)  # create, update, delete, restore
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True)
    user_name = db.Column(db.String(100), nullable=True)
    changes = db.Column(db.Text, nullable=True)  # JSON of changed fields
    timestamp = db.Column(db.DateTime, default=datetime.utcnow, index=True)
    ip_address = db.Column(db.String(45), nullable=True)

    # Composite index for efficient querying
    __table_args__ = (
        db.Index('idx_audit_table_record', 'table_name', 'record_id'),
        db.Index('idx_audit_user_time', 'user_id', 'timestamp'),
    )

    @staticmethod
    def log(table_name, record_id, action, user_id=None, user_name=None,
            changes=None, ip_address=None):
        """Create an audit log entry."""
        log_entry = AuditLog(
            table_name=table_name,
            record_id=record_id,
            action=action,
            user_id=user_id,
            user_name=user_name,
            changes=json.dumps(changes) if changes else None,
            ip_address=ip_address
        )
        db.session.add(log_entry)
        return log_entry

    def get_changes(self):
        """Get the changes as a dictionary."""
        if self.changes:
            try:
                return json.loads(self.changes)
            except (json.JSONDecodeError, TypeError):
                return {}
        return {}


def audit_changes(old_data, new_data, fields_to_track=None):
    """
    Compare old and new data to identify changes.

    Args:
        old_data: Dict of old values
        new_data: Dict of new values
        fields_to_track: Optional list of fields to track (tracks all if None)

    Returns:
        Dict of changed fields with old and new values
    """
    changes = {}
    fields = fields_to_track or set(old_data.keys()) | set(new_data.keys())

    for field in fields:
        old_val = old_data.get(field)
        new_val = new_data.get(field)
        if old_val != new_val:
            changes[field] = {'old': old_val, 'new': new_val}

    return changes


# ==================== USER MODEL ====================

class User(UserMixin, db.Model):
    __tablename__ = 'users'

    id = db.Column(db.Integer, primary_key=True)
    notion_id = db.Column(db.String(50), unique=True, nullable=True, index=True)
    student_id = db.Column(db.String(20), unique=True, nullable=True, index=True)
    email = db.Column(db.String(120), unique=True, nullable=True, index=True)
    password_hash = db.Column(db.String(256), nullable=True)
    name = db.Column(db.String(100), nullable=False)
    role = db.Column(db.String(20), nullable=False, default='student', index=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    # Soft delete support
    deleted_at = db.Column(db.DateTime, nullable=True, index=True)
    deleted_by = db.Column(db.Integer, nullable=True)

    # Relationships with eager loading options
    taught_classes = db.relationship('Class', backref='teacher', lazy='dynamic',
                                      foreign_keys='Class.teacher_id')
    enrollments = db.relationship('ClassEnrollment', backref='student', lazy='dynamic')
    quiz_attempts = db.relationship('QuizAttempt', backref='student', lazy='dynamic')

    # Composite indexes for common queries
    __table_args__ = (
        db.Index('idx_user_role_deleted', 'role', 'deleted_at'),
        db.Index('idx_user_email_role', 'email', 'role'),
    )

    @property
    def is_deleted(self):
        return self.deleted_at is not None

    @staticmethod
    def generate_student_id():
        """Generate a unique student ID like STU-0001."""
        last_student = User.query.filter(
            User.student_id.isnot(None),
            User.student_id.like('STU-%'),
            User.deleted_at.is_(None)
        ).order_by(User.student_id.desc()).first()

        if last_student and last_student.student_id:
            try:
                last_num = int(last_student.student_id.split('-')[1])
                new_num = last_num + 1
            except (IndexError, ValueError):
                new_num = 1
        else:
            new_num = 1

        return f"STU-{new_num:04d}"

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        if self.password_hash is None:
            return False
        return check_password_hash(self.password_hash, password)

    def is_teacher(self):
        return self.role == 'teacher'

    def is_student(self):
        return self.role == 'student'

    def is_admin(self):
        return self.role == 'admin'

    def requires_password(self):
        return self.role == 'teacher'

    def can_login_without_password(self):
        return self.role == 'student' and self.password_hash is None

    def get_display_name(self):
        if self.role == 'student' and self.student_id:
            return f"{self.name} ({self.student_id})"
        return self.name

    def soft_delete(self, deleted_by_id=None):
        self.deleted_at = datetime.utcnow()
        self.deleted_by = deleted_by_id

    def restore(self):
        self.deleted_at = None
        self.deleted_by = None

    @classmethod
    def query_active(cls):
        return cls.query.filter(cls.deleted_at.is_(None))


# ==================== CLASS MODEL ====================

class Class(db.Model):
    __tablename__ = 'classes'

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    grade_level = db.Column(db.String(50), nullable=True)
    teacher_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False, index=True)
    join_code = db.Column(db.String(8), unique=True, nullable=False, index=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    # Soft delete support
    deleted_at = db.Column(db.DateTime, nullable=True, index=True)
    deleted_by = db.Column(db.Integer, nullable=True)

    # Relationships
    enrollments = db.relationship('ClassEnrollment', backref='class_', lazy='dynamic')
    quizzes = db.relationship('Quiz', backref='class_', lazy='dynamic')

    # Composite indexes
    __table_args__ = (
        db.Index('idx_class_teacher_deleted', 'teacher_id', 'deleted_at'),
    )

    @property
    def is_deleted(self):
        return self.deleted_at is not None

    @staticmethod
    def generate_join_code():
        return secrets.token_hex(4).upper()

    @property
    def students(self):
        return User.query.join(ClassEnrollment).filter(
            ClassEnrollment.class_id == self.id,
            User.role == 'student',
            User.deleted_at.is_(None)
        )

    @property
    def student_count(self):
        """Get count of active enrolled students."""
        return self.students.count()

    def soft_delete(self, deleted_by_id=None):
        self.deleted_at = datetime.utcnow()
        self.deleted_by = deleted_by_id

    def restore(self):
        self.deleted_at = None
        self.deleted_by = None

    @classmethod
    def query_active(cls):
        return cls.query.filter(cls.deleted_at.is_(None))


# ==================== CLASS ENROLLMENT ====================

class ClassEnrollment(db.Model):
    __tablename__ = 'class_enrollments'

    id = db.Column(db.Integer, primary_key=True)
    class_id = db.Column(db.Integer, db.ForeignKey('classes.id'), nullable=False)
    student_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    enrolled_at = db.Column(db.DateTime, default=datetime.utcnow)

    # Composite index for enrollment lookups
    __table_args__ = (
        db.UniqueConstraint('class_id', 'student_id'),
        db.Index('idx_enrollment_class_student', 'class_id', 'student_id'),
        db.Index('idx_enrollment_student', 'student_id'),
    )


# ==================== QUIZ MODEL ====================

class Quiz(SoftDeleteMixin, TimestampMixin, db.Model):
    __tablename__ = 'quizzes'

    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(200), nullable=False)
    description = db.Column(db.Text)
    teacher_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False, index=True)
    class_id = db.Column(db.Integer, db.ForeignKey('classes.id'), index=True)

    quiz_type = db.Column(db.String(20), default='standard')
    time_limit = db.Column(db.Integer)
    time_per_question = db.Column(db.Integer)
    allow_retries = db.Column(db.Boolean, default=True)
    max_retries = db.Column(db.Integer, default=3)
    shuffle_questions = db.Column(db.Boolean, default=False)
    show_hints = db.Column(db.Boolean, default=True)
    hint_penalty = db.Column(db.Float, default=0.1)

    is_published = db.Column(db.Boolean, default=False, index=True)

    # Override mixin columns to include in model explicitly
    created_at = db.Column(db.DateTime, default=datetime.utcnow, index=True)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    deleted_at = db.Column(db.DateTime, nullable=True, index=True)
    deleted_by = db.Column(db.Integer, nullable=True)

    # Relationships
    questions = db.relationship('Question', backref='quiz', lazy='dynamic',
                                 order_by='Question.order_index')
    attempts = db.relationship('QuizAttempt', backref='quiz', lazy='dynamic')
    teacher = db.relationship('User', foreign_keys=[teacher_id])

    # Composite indexes
    __table_args__ = (
        db.Index('idx_quiz_teacher_published', 'teacher_id', 'is_published'),
        db.Index('idx_quiz_class_published', 'class_id', 'is_published', 'deleted_at'),
    )

    @property
    def question_count(self):
        """Get count of active questions."""
        return Question.query.filter(
            Question.quiz_id == self.id,
            Question.deleted_at.is_(None)
        ).count()


# ==================== QUESTION MODEL ====================

class Question(SoftDeleteMixin, db.Model):
    __tablename__ = 'questions'

    id = db.Column(db.Integer, primary_key=True)
    quiz_id = db.Column(db.Integer, db.ForeignKey('quizzes.id'), nullable=False, index=True)

    question_type = db.Column(db.String(20), nullable=False)
    content = db.Column(db.Text, nullable=False)
    correct_answer = db.Column(db.Text, nullable=False)
    points = db.Column(db.Float, default=1.0)
    difficulty_level = db.Column(db.Integer, default=3)

    concept_tags = db.Column(db.Text, default='[]')
    hints = db.Column(db.Text, default='[]')
    resource_url = db.Column(db.String(500), nullable=True)
    resource_title = db.Column(db.String(200), nullable=True)
    misconceptions = db.Column(db.Text, default='[]')

    order_index = db.Column(db.Integer, default=0)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    # Soft delete
    deleted_at = db.Column(db.DateTime, nullable=True, index=True)
    deleted_by = db.Column(db.Integer, nullable=True)

    # Relationships
    responses = db.relationship('QuestionResponse', backref='question', lazy='dynamic')

    # Composite indexes
    __table_args__ = (
        db.Index('idx_question_quiz_order', 'quiz_id', 'order_index'),
        db.Index('idx_question_quiz_deleted', 'quiz_id', 'deleted_at'),
    )

    def get_content(self):
        try:
            return json.loads(self.content)
        except (json.JSONDecodeError, TypeError):
            return {}

    def set_content(self, data):
        self.content = json.dumps(data)

    def get_correct_answer(self):
        try:
            return json.loads(self.correct_answer)
        except (json.JSONDecodeError, TypeError):
            return self.correct_answer

    def set_correct_answer(self, data):
        self.correct_answer = json.dumps(data)

    def get_concept_tags(self):
        try:
            return json.loads(self.concept_tags)
        except (json.JSONDecodeError, TypeError):
            return []

    def set_concept_tags(self, tags):
        self.concept_tags = json.dumps(tags)

    def get_hints(self):
        try:
            return json.loads(self.hints)
        except (json.JSONDecodeError, TypeError):
            return []

    def set_hints(self, hints_list):
        self.hints = json.dumps(hints_list)

    def get_misconceptions(self):
        try:
            return json.loads(self.misconceptions) if self.misconceptions else []
        except (json.JSONDecodeError, TypeError):
            return []

    def set_misconceptions(self, misconceptions_list):
        self.misconceptions = json.dumps(misconceptions_list)

    def get_resource(self):
        if self.resource_url:
            return {'url': self.resource_url, 'title': self.resource_title or 'Learning Resource'}
        return None


# ==================== QUIZ ATTEMPT ====================

class QuizAttempt(db.Model):
    __tablename__ = 'quiz_attempts'

    id = db.Column(db.Integer, primary_key=True)
    quiz_id = db.Column(db.Integer, db.ForeignKey('quizzes.id'), nullable=False, index=True)
    student_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False, index=True)

    started_at = db.Column(db.DateTime, default=datetime.utcnow, index=True)
    completed_at = db.Column(db.DateTime)

    score = db.Column(db.Float)
    max_score = db.Column(db.Float)

    status = db.Column(db.String(20), default='in_progress', index=True)
    current_difficulty = db.Column(db.Float, default=3.0)

    # Relationships
    responses = db.relationship('QuestionResponse', backref='attempt', lazy='dynamic')
    behavior_events = db.relationship('BehaviorEvent', backref='attempt', lazy='dynamic')

    # Composite indexes for common queries
    __table_args__ = (
        db.Index('idx_attempt_quiz_student', 'quiz_id', 'student_id'),
        db.Index('idx_attempt_student_status', 'student_id', 'status'),
        db.Index('idx_attempt_status_started', 'status', 'started_at'),
    )

    def calculate_score(self):
        total_earned = 0
        total_possible = 0
        for r in self.responses:
            total_earned += r.points_earned or 0
            if r.question and not r.question.is_deleted:
                total_possible += r.question.points or 0
        self.score = total_earned
        self.max_score = total_possible
        return total_earned, total_possible

    @property
    def percentage(self):
        if self.max_score and self.max_score > 0:
            return round((self.score or 0) / self.max_score * 100, 1)
        return 0

    @property
    def is_abandoned(self):
        """Check if attempt has been abandoned (in_progress for more than 24 hours)."""
        if self.status != 'in_progress':
            return False
        elapsed = datetime.utcnow() - self.started_at
        return elapsed.total_seconds() > 86400  # 24 hours


# ==================== QUESTION RESPONSE ====================

class QuestionResponse(db.Model):
    __tablename__ = 'question_responses'

    id = db.Column(db.Integer, primary_key=True)
    attempt_id = db.Column(db.Integer, db.ForeignKey('quiz_attempts.id'), nullable=False, index=True)
    question_id = db.Column(db.Integer, db.ForeignKey('questions.id'), nullable=False, index=True)

    student_answer = db.Column(db.Text)
    is_correct = db.Column(db.Boolean)
    points_earned = db.Column(db.Float, default=0)

    time_spent_seconds = db.Column(db.Float)
    started_at = db.Column(db.DateTime)
    submitted_at = db.Column(db.DateTime)

    hints_used = db.Column(db.Integer, default=0)
    retry_count = db.Column(db.Integer, default=0)

    # Composite index
    __table_args__ = (
        db.Index('idx_response_attempt_question', 'attempt_id', 'question_id'),
    )

    def get_student_answer(self):
        if self.student_answer:
            try:
                return json.loads(self.student_answer)
            except (json.JSONDecodeError, TypeError):
                return self.student_answer
        return None

    def set_student_answer(self, answer):
        self.student_answer = json.dumps(answer)


# ==================== BEHAVIOR EVENT ====================

class BehaviorEvent(db.Model):
    __tablename__ = 'behavior_events'

    id = db.Column(db.Integer, primary_key=True)
    attempt_id = db.Column(db.Integer, db.ForeignKey('quiz_attempts.id'), nullable=True, index=True)
    question_id = db.Column(db.Integer, db.ForeignKey('questions.id'), index=True)

    event_type = db.Column(db.String(30), nullable=False, index=True)
    event_data = db.Column(db.Text, default='{}')
    timestamp = db.Column(db.DateTime, default=datetime.utcnow, index=True)

    # Composite indexes
    __table_args__ = (
        db.Index('idx_behavior_attempt_type', 'attempt_id', 'event_type'),
        db.Index('idx_behavior_type_time', 'event_type', 'timestamp'),
    )

    def get_event_data(self):
        try:
            return json.loads(self.event_data)
        except (json.JSONDecodeError, TypeError):
            return {}

    def set_event_data(self, data):
        self.event_data = json.dumps(data)


# ==================== CONCEPT MASTERY ====================

class ConceptMastery(db.Model):
    __tablename__ = 'concept_mastery'

    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False, index=True)
    concept_tag = db.Column(db.String(100), nullable=False, index=True)

    correct_count = db.Column(db.Integer, default=0)
    total_count = db.Column(db.Integer, default=0)
    mastery_score = db.Column(db.Float, default=0)

    last_updated = db.Column(db.DateTime, default=datetime.utcnow)

    # Composite indexes
    __table_args__ = (
        db.UniqueConstraint('student_id', 'concept_tag'),
        db.Index('idx_mastery_student_concept', 'student_id', 'concept_tag'),
        db.Index('idx_mastery_score', 'mastery_score'),
    )

    def update_mastery(self, is_correct):
        if self.total_count is None:
            self.total_count = 0
        if self.correct_count is None:
            self.correct_count = 0

        self.total_count += 1
        if is_correct:
            self.correct_count += 1
        self.mastery_score = self.correct_count / self.total_count if self.total_count > 0 else 0
        self.last_updated = datetime.utcnow()


# ==================== CLASSROOM BEHAVIOR SESSION ====================

class ClassroomBehaviorSession(db.Model):
    """Stores classroom behavior data from the monitoring system.
    Maps to ICAN Eduspace Ontology data sources."""
    __tablename__ = 'classroom_behavior_sessions'

    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True, index=True)
    person_name = db.Column(db.String(200), nullable=True)  # Name from monitoring system
    monitoring_session_id = db.Column(db.String(50), nullable=False, index=True)
    session_date = db.Column(db.DateTime, nullable=False)
    subject = db.Column(db.String(100), nullable=True)

    # Ontology Source 1: Learning Behavior
    behavior_counts = db.Column(db.Text, default='{}')    # JSON: {"reading": 5, "writing": 3, ...}
    behavior_durations = db.Column(db.Text, default='{}')  # JSON: {"reading": 240.5, ...}

    # Ontology Source 4: Emotional/Behavioral
    engagement_score = db.Column(db.Float, nullable=True)     # 0-100
    attention_score = db.Column(db.Float, nullable=True)      # 0-100
    participation_count = db.Column(db.Integer, default=0)    # hand_raising + discussing
    distraction_count = db.Column(db.Integer, default=0)      # phone + sleeping + bored

    # Ontology Source 6: Teacher Analysis
    ai_analysis = db.Column(db.Text, nullable=True)

    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    # Relationships
    student = db.relationship('User', backref=db.backref('classroom_sessions', lazy='dynamic'))

    # Indexes
    __table_args__ = (
        db.Index('idx_behavior_session_student', 'student_id', 'session_date'),
        db.Index('idx_behavior_session_monitoring', 'monitoring_session_id'),
    )

    def get_behavior_counts(self):
        try:
            return json.loads(self.behavior_counts) if self.behavior_counts else {}
        except (json.JSONDecodeError, TypeError):
            return {}

    def set_behavior_counts(self, data):
        self.behavior_counts = json.dumps(data)

    def get_behavior_durations(self):
        try:
            return json.loads(self.behavior_durations) if self.behavior_durations else {}
        except (json.JSONDecodeError, TypeError):
            return {}

    def set_behavior_durations(self, data):
        self.behavior_durations = json.dumps(data)

    def to_dict(self):
        return {
            'id': self.id,
            'student_id': self.student_id,
            'person_name': self.person_name,
            'monitoring_session_id': self.monitoring_session_id,
            'session_date': self.session_date.isoformat() if self.session_date else None,
            'subject': self.subject,
            'behavior_counts': self.get_behavior_counts(),
            'behavior_durations': self.get_behavior_durations(),
            'engagement_score': self.engagement_score,
            'attention_score': self.attention_score,
            'participation_count': self.participation_count,
            'distraction_count': self.distraction_count,
            'ai_analysis': self.ai_analysis,
            'created_at': self.created_at.isoformat() if self.created_at else None,
        }


# ==================== HELPER FUNCTIONS ====================

def cleanup_abandoned_attempts(hours=24):
    """
    Mark abandoned quiz attempts as 'abandoned'.
    Should be called periodically via a scheduled task.
    """
    from datetime import timedelta
    cutoff = datetime.utcnow() - timedelta(hours=hours)

    abandoned = QuizAttempt.query.filter(
        QuizAttempt.status == 'in_progress',
        QuizAttempt.started_at < cutoff
    ).all()

    count = 0
    for attempt in abandoned:
        attempt.status = 'abandoned'
        count += 1

    if count > 0:
        db.session.commit()

    return count
