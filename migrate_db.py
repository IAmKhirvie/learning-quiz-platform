#!/usr/bin/env python3
"""
Database migration script for the Learning Quiz Platform.
Adds new columns for soft deletes, audit trail, and optimized indexes.

Usage:
    python migrate_db.py

This script is idempotent - it can be run multiple times safely.
"""

import sqlite3
import os
import sys
from datetime import datetime

# Database path
DB_PATH = os.path.join(os.path.dirname(__file__), 'instance', 'database.db')


def get_connection():
    """Get database connection."""
    if not os.path.exists(DB_PATH):
        print(f"Database not found at {DB_PATH}")
        print("Creating new database with all tables...")
        return None
    return sqlite3.connect(DB_PATH)


def column_exists(cursor, table, column):
    """Check if a column exists in a table."""
    cursor.execute(f"PRAGMA table_info({table})")
    columns = [row[1] for row in cursor.fetchall()]
    return column in columns


def table_exists(cursor, table):
    """Check if a table exists."""
    cursor.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name=?",
        (table,)
    )
    return cursor.fetchone() is not None


def index_exists(cursor, index_name):
    """Check if an index exists."""
    cursor.execute(
        "SELECT name FROM sqlite_master WHERE type='index' AND name=?",
        (index_name,)
    )
    return cursor.fetchone() is not None


def migrate():
    """Run all migrations."""
    conn = get_connection()
    if conn is None:
        # Database doesn't exist, run the app to create it
        print("Please run the Flask app once to create the database, then run this script again.")
        return

    cursor = conn.cursor()
    migrations_run = []

    try:
        # ==================== NOTION INTEGRATION ====================

        # Users table - add notion_id for Notion integration
        if not column_exists(cursor, 'users', 'notion_id'):
            print("Adding notion_id column to users table...")
            cursor.execute("ALTER TABLE users ADD COLUMN notion_id VARCHAR(50)")
            migrations_run.append("users.notion_id")

        # ==================== SOFT DELETE COLUMNS ====================

        # Users table
        if not column_exists(cursor, 'users', 'deleted_at'):
            print("Adding deleted_at column to users table...")
            cursor.execute("ALTER TABLE users ADD COLUMN deleted_at DATETIME")
            migrations_run.append("users.deleted_at")

        if not column_exists(cursor, 'users', 'deleted_by'):
            print("Adding deleted_by column to users table...")
            cursor.execute("ALTER TABLE users ADD COLUMN deleted_by INTEGER")
            migrations_run.append("users.deleted_by")

        # Classes table
        if not column_exists(cursor, 'classes', 'deleted_at'):
            print("Adding deleted_at column to classes table...")
            cursor.execute("ALTER TABLE classes ADD COLUMN deleted_at DATETIME")
            migrations_run.append("classes.deleted_at")

        if not column_exists(cursor, 'classes', 'deleted_by'):
            print("Adding deleted_by column to classes table...")
            cursor.execute("ALTER TABLE classes ADD COLUMN deleted_by INTEGER")
            migrations_run.append("classes.deleted_by")

        # Quizzes table
        if not column_exists(cursor, 'quizzes', 'deleted_at'):
            print("Adding deleted_at column to quizzes table...")
            cursor.execute("ALTER TABLE quizzes ADD COLUMN deleted_at DATETIME")
            migrations_run.append("quizzes.deleted_at")

        if not column_exists(cursor, 'quizzes', 'deleted_by'):
            print("Adding deleted_by column to quizzes table...")
            cursor.execute("ALTER TABLE quizzes ADD COLUMN deleted_by INTEGER")
            migrations_run.append("quizzes.deleted_by")

        # Questions table
        if not column_exists(cursor, 'questions', 'deleted_at'):
            print("Adding deleted_at column to questions table...")
            cursor.execute("ALTER TABLE questions ADD COLUMN deleted_at DATETIME")
            migrations_run.append("questions.deleted_at")

        if not column_exists(cursor, 'questions', 'deleted_by'):
            print("Adding deleted_by column to questions table...")
            cursor.execute("ALTER TABLE questions ADD COLUMN deleted_by INTEGER")
            migrations_run.append("questions.deleted_by")

        # ==================== AUDIT LOG TABLE ====================

        if not table_exists(cursor, 'audit_logs'):
            print("Creating audit_logs table...")
            cursor.execute("""
                CREATE TABLE audit_logs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    table_name VARCHAR(50) NOT NULL,
                    record_id INTEGER NOT NULL,
                    action VARCHAR(20) NOT NULL,
                    user_id INTEGER,
                    user_name VARCHAR(100),
                    changes TEXT,
                    timestamp DATETIME DEFAULT CURRENT_TIMESTAMP,
                    ip_address VARCHAR(45),
                    FOREIGN KEY (user_id) REFERENCES users(id)
                )
            """)
            migrations_run.append("audit_logs table")

        # ==================== INDEXES ====================

        # User indexes
        if not index_exists(cursor, 'idx_user_notion_id'):
            print("Creating index idx_user_notion_id...")
            cursor.execute("CREATE UNIQUE INDEX idx_user_notion_id ON users(notion_id) WHERE notion_id IS NOT NULL")
            migrations_run.append("idx_user_notion_id")

        if not index_exists(cursor, 'idx_user_role_deleted'):
            print("Creating index idx_user_role_deleted...")
            cursor.execute("CREATE INDEX idx_user_role_deleted ON users(role, deleted_at)")
            migrations_run.append("idx_user_role_deleted")

        if not index_exists(cursor, 'idx_user_email_role'):
            print("Creating index idx_user_email_role...")
            cursor.execute("CREATE INDEX idx_user_email_role ON users(email, role)")
            migrations_run.append("idx_user_email_role")

        # Class indexes
        if not index_exists(cursor, 'idx_class_teacher_deleted'):
            print("Creating index idx_class_teacher_deleted...")
            cursor.execute("CREATE INDEX idx_class_teacher_deleted ON classes(teacher_id, deleted_at)")
            migrations_run.append("idx_class_teacher_deleted")

        # Enrollment indexes
        if not index_exists(cursor, 'idx_enrollment_class_student'):
            print("Creating index idx_enrollment_class_student...")
            cursor.execute("CREATE INDEX idx_enrollment_class_student ON class_enrollments(class_id, student_id)")
            migrations_run.append("idx_enrollment_class_student")

        if not index_exists(cursor, 'idx_enrollment_student'):
            print("Creating index idx_enrollment_student...")
            cursor.execute("CREATE INDEX idx_enrollment_student ON class_enrollments(student_id)")
            migrations_run.append("idx_enrollment_student")

        # Quiz indexes
        if not index_exists(cursor, 'idx_quiz_teacher_published'):
            print("Creating index idx_quiz_teacher_published...")
            cursor.execute("CREATE INDEX idx_quiz_teacher_published ON quizzes(teacher_id, is_published)")
            migrations_run.append("idx_quiz_teacher_published")

        if not index_exists(cursor, 'idx_quiz_class_published'):
            print("Creating index idx_quiz_class_published...")
            cursor.execute("CREATE INDEX idx_quiz_class_published ON quizzes(class_id, is_published, deleted_at)")
            migrations_run.append("idx_quiz_class_published")

        # Question indexes
        if not index_exists(cursor, 'idx_question_quiz_order'):
            print("Creating index idx_question_quiz_order...")
            cursor.execute("CREATE INDEX idx_question_quiz_order ON questions(quiz_id, order_index)")
            migrations_run.append("idx_question_quiz_order")

        if not index_exists(cursor, 'idx_question_quiz_deleted'):
            print("Creating index idx_question_quiz_deleted...")
            cursor.execute("CREATE INDEX idx_question_quiz_deleted ON questions(quiz_id, deleted_at)")
            migrations_run.append("idx_question_quiz_deleted")

        # Quiz attempt indexes
        if not index_exists(cursor, 'idx_attempt_quiz_student'):
            print("Creating index idx_attempt_quiz_student...")
            cursor.execute("CREATE INDEX idx_attempt_quiz_student ON quiz_attempts(quiz_id, student_id)")
            migrations_run.append("idx_attempt_quiz_student")

        if not index_exists(cursor, 'idx_attempt_student_status'):
            print("Creating index idx_attempt_student_status...")
            cursor.execute("CREATE INDEX idx_attempt_student_status ON quiz_attempts(student_id, status)")
            migrations_run.append("idx_attempt_student_status")

        if not index_exists(cursor, 'idx_attempt_status_started'):
            print("Creating index idx_attempt_status_started...")
            cursor.execute("CREATE INDEX idx_attempt_status_started ON quiz_attempts(status, started_at)")
            migrations_run.append("idx_attempt_status_started")

        # Question response indexes
        if not index_exists(cursor, 'idx_response_attempt_question'):
            print("Creating index idx_response_attempt_question...")
            cursor.execute("CREATE INDEX idx_response_attempt_question ON question_responses(attempt_id, question_id)")
            migrations_run.append("idx_response_attempt_question")

        # Behavior event indexes
        if not index_exists(cursor, 'idx_behavior_attempt_type'):
            print("Creating index idx_behavior_attempt_type...")
            cursor.execute("CREATE INDEX idx_behavior_attempt_type ON behavior_events(attempt_id, event_type)")
            migrations_run.append("idx_behavior_attempt_type")

        if not index_exists(cursor, 'idx_behavior_type_time'):
            print("Creating index idx_behavior_type_time...")
            cursor.execute("CREATE INDEX idx_behavior_type_time ON behavior_events(event_type, timestamp)")
            migrations_run.append("idx_behavior_type_time")

        # Concept mastery indexes
        if not index_exists(cursor, 'idx_mastery_student_concept'):
            print("Creating index idx_mastery_student_concept...")
            cursor.execute("CREATE INDEX idx_mastery_student_concept ON concept_mastery(student_id, concept_tag)")
            migrations_run.append("idx_mastery_student_concept")

        if not index_exists(cursor, 'idx_mastery_score'):
            print("Creating index idx_mastery_score...")
            cursor.execute("CREATE INDEX idx_mastery_score ON concept_mastery(mastery_score)")
            migrations_run.append("idx_mastery_score")

        # Audit log indexes
        if table_exists(cursor, 'audit_logs'):
            if not index_exists(cursor, 'idx_audit_table_record'):
                print("Creating index idx_audit_table_record...")
                cursor.execute("CREATE INDEX idx_audit_table_record ON audit_logs(table_name, record_id)")
                migrations_run.append("idx_audit_table_record")

            if not index_exists(cursor, 'idx_audit_user_time'):
                print("Creating index idx_audit_user_time...")
                cursor.execute("CREATE INDEX idx_audit_user_time ON audit_logs(user_id, timestamp)")
                migrations_run.append("idx_audit_user_time")

        # Commit all changes
        conn.commit()

        if migrations_run:
            print(f"\nMigration complete! Applied {len(migrations_run)} changes:")
            for m in migrations_run:
                print(f"  - {m}")
        else:
            print("\nDatabase is up to date. No migrations needed.")

    except Exception as e:
        print(f"Error during migration: {e}")
        conn.rollback()
        sys.exit(1)
    finally:
        conn.close()


if __name__ == '__main__':
    print("=" * 50)
    print("Learning Quiz Platform - Database Migration")
    print("=" * 50)
    print(f"Database: {DB_PATH}")
    print()
    migrate()
