from flask import (
    Flask,
    render_template,
    request,
    redirect,
    url_for,
    flash,
    jsonify,
    send_from_directory,
)
from flask_login import (
    LoginManager,
    login_user,
    logout_user,
    login_required,
    current_user,
)
from flask_wtf.csrf import CSRFProtect
from config import Config
from models import (
    db,
    User,
    Class,
    ClassEnrollment,
    Quiz,
    Question,
    QuizAttempt,
    QuestionResponse,
    BehaviorEvent,
    ConceptMastery,
    AuditLog,
    ClassroomBehaviorSession,
    cleanup_abandoned_attempts,
)
from datetime import datetime
import json
import logging
import os
from functools import wraps
from utils.image_generator import ImageGenerator, generate_quiz_image
from utils.rate_limiter import (
    rate_limit,
    login_rate_limit,
    quiz_submit_rate_limit,
    hint_rate_limit,
    ai_generation_rate_limit,
    image_generation_rate_limit,
)
from utils.validators import (
    validate_json_request,
    Schema,
    sanitize_string,
    QUIZ_SUBMIT_SCHEMA,
    QUIZ_COMPLETE_SCHEMA,
    HINT_REQUEST_SCHEMA,
    BEHAVIOR_EVENT_SCHEMA,
    AI_GENERATE_SCHEMA,
    IMAGE_GENERATE_SCHEMA,
)
from utils.pagination import Pagination, paginate_query, paginated_response

# Configure logging
log_level = (
    logging.DEBUG
    if os.environ.get("FLASK_DEBUG", "false").lower() == "true"
    else logging.INFO
)
logging.basicConfig(
    level=log_level,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    handlers=[logging.StreamHandler()],
)
logger = logging.getLogger(__name__)

app = Flask(__name__)

# Load environment-specific configuration
env = os.environ.get("FLASK_ENV", "development")
if env == "production":
    from config import ProductionConfig

    app.config.from_object(ProductionConfig)
else:
    app.config.from_object(Config)

db.init_app(app)
csrf = CSRFProtect(app)

login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = "login"


@login_manager.user_loader
def load_user(user_id):
    return db.session.get(User, int(user_id))


# CORS and security headers
@app.after_request
def add_security_headers(response):
    # Allow credentials for same-origin requests
    origin = request.headers.get("Origin")
    if origin:
        response.headers["Access-Control-Allow-Origin"] = origin
        response.headers["Access-Control-Allow-Credentials"] = "true"
        response.headers["Access-Control-Allow-Headers"] = "Content-Type, X-CSRFToken"
        response.headers["Access-Control-Allow-Methods"] = (
            "GET, POST, PUT, DELETE, OPTIONS"
        )

    # Add Cloudflare security headers in production
    if app.config.get("ENV") == "production":
        security_headers = app.config.get("SECURITY_HEADERS", {})
        for header, value in security_headers.items():
            response.headers[header] = value

    return response


# Role decorators
def teacher_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if not current_user.is_authenticated or not current_user.is_teacher():
            flash("Access denied. Teachers only.", "error")
            return redirect(url_for("index"))
        return f(*args, **kwargs)

    return decorated_function


def student_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if not current_user.is_authenticated or not current_user.is_student():
            flash("Access denied. Students only.", "error")
            return redirect(url_for("index"))
        return f(*args, **kwargs)

    return decorated_function


# ==================== ERROR HANDLERS ====================


def get_dashboard_url():
    """Get the appropriate dashboard URL for the current user."""
    try:
        if current_user and current_user.is_authenticated:
            if current_user.is_teacher():
                return url_for("teacher_dashboard")
            elif current_user.is_student():
                return url_for("student_dashboard")
    except Exception:
        pass
    return url_for("login")


def is_api_request():
    """Check if the request expects JSON response."""
    return (
        request.is_json
        or request.headers.get("Accept", "").startswith("application/json")
        or request.path.startswith("/api/")
    )


@app.errorhandler(404)
def not_found_error(error):
    if is_api_request():
        return jsonify(
            {
                "error": "not_found",
                "message": "The requested resource was not found.",
                "redirect": get_dashboard_url(),
            }
        ), 404

    # Avoid redirect loops - if already on auth pages, show simple error
    if request.path in ["/login", "/register", "/logout"]:
        return render_template("errors/404.html"), 404

    flash("The page you requested was not found.", "error")
    return redirect(get_dashboard_url())


@app.errorhandler(500)
def internal_error(error):
    db.session.rollback()
    logger.error(f"Internal server error: {error}")

    if is_api_request():
        return jsonify(
            {
                "error": "server_error",
                "message": "An internal server error occurred. Please try again later.",
                "redirect": get_dashboard_url(),
            }
        ), 500

    flash("An unexpected error occurred. Please try again.", "error")
    return redirect(get_dashboard_url())


@app.errorhandler(403)
def forbidden_error(error):
    if is_api_request():
        return jsonify(
            {
                "error": "forbidden",
                "message": "You do not have permission to access this resource.",
                "redirect": get_dashboard_url(),
            }
        ), 403

    flash("You do not have permission to access that page.", "error")
    return redirect(get_dashboard_url())


@app.errorhandler(400)
def bad_request_error(error):
    if is_api_request():
        return jsonify(
            {
                "error": "bad_request",
                "message": str(error.description)
                if hasattr(error, "description")
                else "Bad request.",
            }
        ), 400

    flash("Invalid request.", "error")
    return redirect(get_dashboard_url())


@app.errorhandler(429)
def rate_limit_error(error):
    if is_api_request():
        return jsonify(
            {
                "error": "rate_limit_exceeded",
                "message": "Too many requests. Please slow down.",
                "retry_after": 60,
            }
        ), 429

    flash("Too many requests. Please wait a moment before trying again.", "warning")
    return redirect(get_dashboard_url())


# ==================== CONTEXT PROCESSORS ====================


@app.context_processor
def inject_user_role():
    """Inject user role into all templates for JS access."""
    if current_user.is_authenticated:
        return {"user_role": current_user.role}
    return {"user_role": None}


# ==================== SCHEDULED TASKS ====================


@app.cli.command("cleanup-abandoned")
def cleanup_abandoned_command():
    """CLI command to cleanup abandoned quiz attempts."""
    count = cleanup_abandoned_attempts()
    print(f"Marked {count} abandoned attempts.")


# ==================== AUTH ROUTES ====================


@app.route("/")
def index():
    if current_user.is_authenticated:
        if current_user.is_teacher():
            return redirect(url_for("teacher_dashboard"))
        else:
            return redirect(url_for("student_dashboard"))
    return render_template("index.html")


@app.route("/login", methods=["GET", "POST"])
def login():
    """Unified login page with dropdowns for both students and teachers from Notion."""
    from utils.notion_client import NotionClient

    if current_user.is_authenticated:
        return redirect(url_for("index"))

    # Fetch teachers and students from Notion
    notion = NotionClient()
    notion_teachers = notion.get_teachers()
    notion_students = notion.get_students()

    if request.method == "POST":
        login_type = request.form.get("login_type", "teacher")
        selected_notion_id = request.form.get("notion_id", "").strip()

        if not selected_notion_id:
            flash("Please select your name.", "error")
        else:
            # Determine role based on login type
            role = "student" if login_type == "student" else "teacher"

            # Find the name from the Notion data
            name = None
            if role == "student":
                for s in notion_students:
                    if s["notion_id"] == selected_notion_id:
                        name = s["name"]
                        break
            else:
                for t in notion_teachers:
                    if t["notion_id"] == selected_notion_id:
                        name = t["name"]
                        break

            if not name:
                flash("Invalid selection. Please try again.", "error")
            else:
                # Check if user already exists in database
                user = User.query.filter_by(notion_id=selected_notion_id).first()

                if not user:
                    # Create new user from Notion data
                    # Generate placeholder email from notion_id (required by old DB schema)
                    placeholder_email = (
                        f"{selected_notion_id.replace('-', '')}@notion.local"
                    )
                    user = User(
                        notion_id=selected_notion_id,
                        email=placeholder_email,
                        name=name,
                        role=role,
                    )
                    if role == "student":
                        user.student_id = User.generate_student_id()
                    db.session.add(user)
                    db.session.commit()

                # Log the user in
                login_user(user)

                if role == "student":
                    return redirect(url_for("student_dashboard"))
                else:
                    next_page = request.args.get("next")
                    if next_page:
                        if (
                            not next_page.startswith("/")
                            or next_page.startswith("//")
                            or next_page.startswith("/\\")
                            or ":" in next_page.split("/")[0]
                        ):
                            next_page = None
                    return redirect(next_page or url_for("teacher_dashboard"))

    return render_template(
        "auth/login.html", teachers=notion_teachers, students=notion_students
    )


@app.route("/logout")
@login_required
def logout():
    logout_user()
    flash("You have been logged out.", "info")
    return redirect(url_for("index"))


# ==================== TEACHER ROUTES ====================


@app.route("/teacher/dashboard")
@login_required
@teacher_required
def teacher_dashboard():
    # Get classes for this teacher (excluding deleted)
    classes = Class.query.filter(
        Class.teacher_id == current_user.id, Class.deleted_at.is_(None)
    ).all()

    quizzes = (
        Quiz.query.filter(Quiz.teacher_id == current_user.id, Quiz.deleted_at.is_(None))
        .order_by(Quiz.created_at.desc())
        .all()
    )

    # Get intervention alerts for struggling students
    alerts = []
    for cls in classes:
        for enrollment in cls.enrollments.all():
            student = enrollment.student
            if student.is_deleted:
                continue
            # Get recent attempts for this student
            recent_attempts = (
                QuizAttempt.query.filter_by(student_id=student.id, status="completed")
                .order_by(QuizAttempt.completed_at.desc())
                .limit(5)
                .all()
            )

            if len(recent_attempts) >= 2:
                # Calculate average score
                scores = []
                for a in recent_attempts:
                    if a.max_score and a.max_score > 0:
                        scores.append((a.score or 0) / a.max_score * 100)

                if scores:
                    avg_score = sum(scores) / len(scores)

                    # Alert if average below 50%
                    if avg_score < 50:
                        alerts.append(
                            {
                                "type": "low_performance",
                                "student": student,
                                "class": cls,
                                "message": f"Averaging {avg_score:.0f}% on last {len(scores)} quizzes",
                                "severity": "danger" if avg_score < 30 else "warning",
                            }
                        )

                    # Alert if declining trend (latest < earliest)
                    elif len(scores) >= 3 and scores[0] < scores[-1] - 15:
                        alerts.append(
                            {
                                "type": "declining",
                                "student": student,
                                "class": cls,
                                "message": f"Performance declining ({scores[-1]:.0f}% → {scores[0]:.0f}%)",
                                "severity": "warning",
                            }
                        )

            # Check for weak concepts
            weak_concepts = ConceptMastery.query.filter(
                ConceptMastery.student_id == student.id,
                ConceptMastery.mastery_score < 0.4,
                ConceptMastery.total_count >= 3,
            ).all()

            for concept in weak_concepts:
                alerts.append(
                    {
                        "type": "weak_concept",
                        "student": student,
                        "class": cls,
                        "message": f'Struggling with "{concept.concept_tag}" ({concept.mastery_score * 100:.0f}% mastery)',
                        "severity": "warning",
                    }
                )

    # Sort alerts by severity (danger first) and limit to 10
    alerts.sort(key=lambda x: 0 if x["severity"] == "danger" else 1)
    alerts = alerts[:10]

    return render_template(
        "teacher/dashboard.html", classes=classes, quizzes=quizzes, alerts=alerts
    )


@app.route("/teacher/class/create", methods=["POST"])
@login_required
@teacher_required
def create_class():
    name = request.form.get("name", "").strip()
    grade_level = request.form.get("grade_level", "").strip()

    if not name:
        flash("Class name is required.", "error")
        return redirect(url_for("teacher_dashboard"))

    new_class = Class(
        name=name,
        grade_level=grade_level or None,
        teacher_id=current_user.id,
        join_code=Class.generate_join_code(),
    )
    db.session.add(new_class)
    db.session.commit()

    flash(f'Class "{name}" created. Join code: {new_class.join_code}', "success")
    return redirect(url_for("teacher_dashboard"))


@app.route("/teacher/class/<int:class_id>")
@login_required
@teacher_required
def view_class(class_id):
    class_ = Class.query.get_or_404(class_id)
    if class_.teacher_id != current_user.id:
        flash("Access denied.", "error")
        return redirect(url_for("teacher_dashboard"))

    students = [e.student for e in class_.enrollments]
    quizzes = class_.quizzes.all()
    return render_template(
        "teacher/class.html", class_=class_, students=students, quizzes=quizzes
    )


# ==================== STUDENT MANAGEMENT ROUTES ====================


@app.route("/teacher/students")
@login_required
@teacher_required
def teacher_students():
    """Unified view of all students across all classes."""
    classes = current_user.taught_classes.all()

    # Get filter parameters
    class_filter = request.args.get("class_id", type=int)
    grade_filter = request.args.get("grade_level", "")
    search = request.args.get("search", "").strip().lower()

    # Collect all students with their class info
    students_data = []
    grade_levels = set()

    for class_ in classes:
        if class_.grade_level:
            grade_levels.add(class_.grade_level)

        # Apply class filter
        if class_filter and class_.id != class_filter:
            continue

        # Apply grade filter
        if grade_filter and class_.grade_level != grade_filter:
            continue

        for enrollment in class_.enrollments:
            student = enrollment.student

            # Apply search filter
            if search and search not in student.name.lower():
                continue

            # Get quiz attempts for this student
            attempts = (
                QuizAttempt.query.join(Quiz)
                .filter(
                    QuizAttempt.student_id == student.id,
                    Quiz.teacher_id == current_user.id,
                )
                .all()
            )

            completed = len([a for a in attempts if a.status == "completed"])
            avg_score = 0
            if completed > 0:
                scores = [
                    (a.score / a.max_score * 100)
                    for a in attempts
                    if a.status == "completed" and a.max_score
                ]
                avg_score = sum(scores) / len(scores) if scores else 0

            # Get behavior data for this student
            attempt_ids = [a.id for a in attempts]
            behavior_events = []
            hints_used = 0
            focus_lost = 0

            if attempt_ids:
                behavior_events = BehaviorEvent.query.filter(
                    BehaviorEvent.attempt_id.in_(attempt_ids)
                ).all()
                hints_used = len(
                    [e for e in behavior_events if e.event_type == "hint_requested"]
                )
                focus_lost = len(
                    [e for e in behavior_events if e.event_type == "focus_lost"]
                )

            # Calculate total hints from responses
            total_hints_from_responses = 0
            for attempt in attempts:
                for resp in attempt.responses:
                    total_hints_from_responses += resp.hints_used or 0

            students_data.append(
                {
                    "student": student,
                    "class": class_,
                    "enrolled_at": enrollment.enrolled_at,
                    "attempts": len(attempts),
                    "completed": completed,
                    "avg_score": round(avg_score, 1),
                    "hints_used": total_hints_from_responses or hints_used,
                    "focus_lost": focus_lost,
                    "behavior_events": len(behavior_events),
                }
            )

    return render_template(
        "teacher/students.html",
        students=students_data,
        classes=classes,
        grade_levels=sorted(grade_levels),
        current_class_filter=class_filter,
        current_grade_filter=grade_filter,
        current_search=search,
    )


@app.route("/teacher/students/hints-breakdown")
@login_required
@teacher_required
def hints_breakdown():
    """Detailed breakdown of hint usage across all students."""
    classes = current_user.taught_classes.all()

    students_data = []
    for class_ in classes:
        for enrollment in class_.enrollments:
            student = enrollment.student

            # Get quiz attempts for this student
            attempts = (
                QuizAttempt.query.join(Quiz)
                .filter(
                    QuizAttempt.student_id == student.id,
                    Quiz.teacher_id == current_user.id,
                )
                .all()
            )

            # Calculate total hints from responses
            total_hints = 0
            questions_with_hints = 0
            total_questions = 0

            for attempt in attempts:
                for resp in attempt.responses:
                    total_questions += 1
                    if resp.hints_used and resp.hints_used > 0:
                        total_hints += resp.hints_used
                        questions_with_hints += 1

            # Also check behavior events for hint_requested
            attempt_ids = [a.id for a in attempts]
            hint_events = 0
            if attempt_ids:
                hint_events = BehaviorEvent.query.filter(
                    BehaviorEvent.attempt_id.in_(attempt_ids),
                    BehaviorEvent.event_type == "hint_requested",
                ).count()

            completed = len([a for a in attempts if a.status == "completed"])
            avg_score = 0
            if completed > 0:
                scores = [
                    (a.score / a.max_score * 100)
                    for a in attempts
                    if a.status == "completed" and a.max_score
                ]
                avg_score = sum(scores) / len(scores) if scores else 0

            students_data.append(
                {
                    "student": student,
                    "class": class_,
                    "total_hints": max(total_hints, hint_events),
                    "questions_with_hints": questions_with_hints,
                    "total_questions": total_questions,
                    "hint_rate": round(
                        (questions_with_hints / total_questions * 100)
                        if total_questions > 0
                        else 0,
                        1,
                    ),
                    "completed_quizzes": completed,
                    "avg_score": round(avg_score, 1),
                }
            )

    # Sort by most hints used
    students_data.sort(key=lambda x: x["total_hints"], reverse=True)

    # Calculate summary stats
    total_hints_all = sum(s["total_hints"] for s in students_data)
    students_with_hints = len([s for s in students_data if s["total_hints"] > 0])
    students_no_hints = len([s for s in students_data if s["total_hints"] == 0])
    avg_hints = round(total_hints_all / len(students_data), 1) if students_data else 0

    return render_template(
        "teacher/hints-breakdown.html",
        students=students_data,
        total_hints=total_hints_all,
        students_with_hints=students_with_hints,
        students_no_hints=students_no_hints,
        avg_hints=avg_hints,
    )


@app.route("/teacher/students/focus-breakdown")
@login_required
@teacher_required
def focus_breakdown():
    """Detailed breakdown of focus/attention across all students."""
    classes = current_user.taught_classes.all()

    students_data = []
    for class_ in classes:
        for enrollment in class_.enrollments:
            student = enrollment.student

            # Get quiz attempts for this student
            attempts = (
                QuizAttempt.query.join(Quiz)
                .filter(
                    QuizAttempt.student_id == student.id,
                    Quiz.teacher_id == current_user.id,
                )
                .all()
            )

            # Get behavior events
            attempt_ids = [a.id for a in attempts]
            focus_lost = 0
            focus_gained = 0
            pause_events = 0
            total_time_away = 0

            if attempt_ids:
                events = (
                    BehaviorEvent.query.filter(
                        BehaviorEvent.attempt_id.in_(attempt_ids)
                    )
                    .order_by(BehaviorEvent.timestamp)
                    .all()
                )

                focus_lost = len([e for e in events if e.event_type == "focus_lost"])
                focus_gained = len(
                    [e for e in events if e.event_type == "focus_gained"]
                )
                pause_events = len(
                    [e for e in events if e.event_type == "pause_detected"]
                )

            completed = len([a for a in attempts if a.status == "completed"])
            avg_score = 0
            if completed > 0:
                scores = [
                    (a.score / a.max_score * 100)
                    for a in attempts
                    if a.status == "completed" and a.max_score
                ]
                avg_score = sum(scores) / len(scores) if scores else 0

            # Calculate focus score (lower is better)
            focus_score = focus_lost + (pause_events * 0.5)

            students_data.append(
                {
                    "student": student,
                    "class": class_,
                    "focus_lost": focus_lost,
                    "focus_gained": focus_gained,
                    "pause_events": pause_events,
                    "focus_score": round(focus_score, 1),
                    "completed_quizzes": completed,
                    "total_attempts": len(attempts),
                    "avg_score": round(avg_score, 1),
                }
            )

    # Sort by focus issues (most issues first)
    students_data.sort(key=lambda x: x["focus_score"], reverse=True)

    # Calculate summary stats
    total_focus_lost = sum(s["focus_lost"] for s in students_data)
    students_with_issues = len([s for s in students_data if s["focus_lost"] > 2])
    students_good_focus = len([s for s in students_data if s["focus_lost"] <= 1])

    return render_template(
        "teacher/focus-breakdown.html",
        students=students_data,
        total_focus_lost=total_focus_lost,
        students_with_issues=students_with_issues,
        students_good_focus=students_good_focus,
    )


@app.route("/teacher/students/completion-breakdown")
@login_required
@teacher_required
def completion_breakdown():
    """Detailed breakdown of quiz completion across all students."""
    classes = current_user.taught_classes.all()

    students_data = []
    all_quizzes = Quiz.query.filter_by(
        teacher_id=current_user.id, is_published=True
    ).all()
    total_available_quizzes = len(all_quizzes)

    for class_ in classes:
        for enrollment in class_.enrollments:
            student = enrollment.student

            # Get quiz attempts for this student
            attempts = (
                QuizAttempt.query.join(Quiz)
                .filter(
                    QuizAttempt.student_id == student.id,
                    Quiz.teacher_id == current_user.id,
                )
                .all()
            )

            completed_attempts = [a for a in attempts if a.status == "completed"]
            in_progress = [a for a in attempts if a.status == "in_progress"]
            abandoned = [a for a in attempts if a.status == "abandoned"]

            # Unique quizzes completed
            unique_quizzes_completed = len(set(a.quiz_id for a in completed_attempts))

            avg_score = 0
            best_score = 0
            if completed_attempts:
                scores = [
                    (a.score / a.max_score * 100)
                    for a in completed_attempts
                    if a.max_score
                ]
                avg_score = sum(scores) / len(scores) if scores else 0
                best_score = max(scores) if scores else 0

            # Calculate total time spent
            total_time = 0
            for attempt in completed_attempts:
                if attempt.completed_at and attempt.started_at:
                    delta = attempt.completed_at - attempt.started_at
                    total_time += delta.total_seconds()

            completion_rate = round(
                (unique_quizzes_completed / total_available_quizzes * 100)
                if total_available_quizzes > 0
                else 0,
                1,
            )

            students_data.append(
                {
                    "student": student,
                    "class": class_,
                    "total_attempts": len(attempts),
                    "completed": len(completed_attempts),
                    "unique_quizzes": unique_quizzes_completed,
                    "in_progress": len(in_progress),
                    "abandoned": len(abandoned),
                    "avg_score": round(avg_score, 1),
                    "best_score": round(best_score, 1),
                    "completion_rate": completion_rate,
                    "total_time_minutes": round(total_time / 60, 1),
                }
            )

    # Sort by completed quizzes (most first)
    students_data.sort(
        key=lambda x: (x["unique_quizzes"], x["completed"]), reverse=True
    )

    # Calculate summary stats
    total_completions = sum(s["completed"] for s in students_data)
    students_with_completions = len([s for s in students_data if s["completed"] > 0])
    students_no_activity = len([s for s in students_data if s["total_attempts"] == 0])
    avg_completion_rate = (
        round(sum(s["completion_rate"] for s in students_data) / len(students_data), 1)
        if students_data
        else 0
    )

    return render_template(
        "teacher/completion-breakdown.html",
        students=students_data,
        total_completions=total_completions,
        students_with_completions=students_with_completions,
        students_no_activity=students_no_activity,
        avg_completion_rate=avg_completion_rate,
        total_available_quizzes=total_available_quizzes,
    )


@app.route("/teacher/class/<int:class_id>/add-student", methods=["POST"])
@login_required
@teacher_required
def add_student_to_class(class_id):
    """Manually add a student to a class."""
    import uuid

    class_ = Class.query.get_or_404(class_id)
    if class_.teacher_id != current_user.id:
        flash("Access denied.", "error")
        return redirect(url_for("teacher_dashboard"))

    student_name = request.form.get("student_name", "").strip()

    if not student_name:
        flash("Student name is required.", "error")
        return redirect(url_for("view_class", class_id=class_id))

    # Generate unique student ID
    new_student_id = User.generate_student_id()

    # Create new student user (no password, placeholder email)
    placeholder_email = f"student_{uuid.uuid4().hex[:8]}@student.local"

    student = User(
        student_id=new_student_id,
        email=placeholder_email,
        name=student_name,
        role="student",
        password_hash=None,  # No password for students
    )
    db.session.add(student)
    db.session.flush()  # Get the student ID

    # Enroll in class
    enrollment = ClassEnrollment(class_id=class_.id, student_id=student.id)
    db.session.add(enrollment)
    db.session.commit()

    flash(
        f'Student "{student_name}" ({new_student_id}) added to {class_.name}.',
        "success",
    )
    return redirect(url_for("view_class", class_id=class_id))


@app.route("/teacher/class/<int:class_id>/import-csv", methods=["POST"])
@login_required
@teacher_required
def import_students_csv(class_id):
    """Import students from CSV file."""
    import csv
    import io
    import uuid

    class_ = Class.query.get_or_404(class_id)
    if class_.teacher_id != current_user.id:
        flash("Access denied.", "error")
        return redirect(url_for("teacher_dashboard"))

    if "csv_file" not in request.files:
        flash("No file uploaded.", "error")
        return redirect(url_for("view_class", class_id=class_id))

    file = request.files["csv_file"]
    if file.filename == "":
        flash("No file selected.", "error")
        return redirect(url_for("view_class", class_id=class_id))

    if not file.filename.endswith(".csv"):
        flash("Please upload a CSV file.", "error")
        return redirect(url_for("view_class", class_id=class_id))

    try:
        # Read CSV content with encoding error handling
        try:
            stream = io.StringIO(file.stream.read().decode("utf-8"))
        except UnicodeDecodeError:
            flash("File encoding error. Please save the CSV file as UTF-8.", "error")
            return redirect(url_for("view_class", class_id=class_id))
        reader = csv.reader(stream)

        # Check for header row
        first_row = next(reader)
        has_header = first_row[0].lower() in ["name", "student_name", "student"]

        if not has_header:
            # Process first row as data
            rows = [first_row] + list(reader)
        else:
            rows = list(reader)

        added_count = 0
        skipped_count = 0

        for row in rows:
            if not row or not row[0].strip():
                continue

            student_name = row[0].strip()
            target_class = class_

            # If second column provided, look for that class
            if len(row) > 1 and row[1].strip():
                class_name = row[1].strip()
                found_class = Class.query.filter_by(
                    name=class_name, teacher_id=current_user.id
                ).first()
                if found_class:
                    target_class = found_class

            # Generate unique student ID
            new_student_id = User.generate_student_id()

            # Create new student (each student gets unique ID even with same name)
            placeholder_email = f"student_{uuid.uuid4().hex[:8]}@student.local"
            student = User(
                student_id=new_student_id,
                email=placeholder_email,
                name=student_name,
                role="student",
                password_hash=None,
            )
            db.session.add(student)
            db.session.flush()

            # Enroll
            enrollment = ClassEnrollment(
                class_id=target_class.id, student_id=student.id
            )
            db.session.add(enrollment)
            added_count += 1

        db.session.commit()

        msg = f"Successfully added {added_count} student(s)."
        if skipped_count > 0:
            msg += f" Skipped {skipped_count} duplicate(s)."
        flash(msg, "success")

    except Exception as e:
        db.session.rollback()
        flash(f"Error processing CSV: {str(e)}", "error")

    return redirect(url_for("view_class", class_id=class_id))


@app.route("/teacher/student/<int:student_id>/remove/<int:class_id>", methods=["POST"])
@login_required
@teacher_required
def remove_student_from_class(student_id, class_id):
    """Remove a student from a class."""
    class_ = Class.query.get_or_404(class_id)
    if class_.teacher_id != current_user.id:
        flash("Access denied.", "error")
        return redirect(url_for("teacher_dashboard"))

    enrollment = ClassEnrollment.query.filter_by(
        class_id=class_id, student_id=student_id
    ).first()

    if enrollment:
        db.session.delete(enrollment)
        db.session.commit()
        flash("Student removed from class.", "success")

    return redirect(url_for("view_class", class_id=class_id))


# ==================== QUIZ ROUTES ====================


@app.route("/teacher/quiz/create", methods=["GET", "POST"])
@login_required
@teacher_required
def create_quiz():
    if request.method == "POST":
        title = request.form.get("title", "").strip()
        description = request.form.get("description", "").strip()
        quiz_type = request.form.get("quiz_type", "standard")
        class_id = request.form.get("class_id")

        if not title:
            flash("Quiz title is required.", "error")
            return redirect(url_for("create_quiz"))

        quiz = Quiz(
            title=title,
            description=description,
            teacher_id=current_user.id,
            class_id=int(class_id) if class_id else None,
            quiz_type=quiz_type,
            time_limit=int(request.form.get("time_limit", 0)) or None,
            allow_retries=request.form.get("allow_retries") == "on",
            max_retries=int(request.form.get("max_retries", 3)),
            shuffle_questions=request.form.get("shuffle_questions") == "on",
            show_hints=request.form.get("show_hints") == "on",
        )
        db.session.add(quiz)
        db.session.commit()

        return redirect(url_for("quiz_builder", quiz_id=quiz.id))

    classes = current_user.taught_classes.all()
    return render_template("teacher/create-quiz.html", classes=classes)


@app.route("/teacher/quiz/<int:quiz_id>/builder")
@login_required
@teacher_required
def quiz_builder(quiz_id):
    quiz = Quiz.query.get_or_404(quiz_id)
    if quiz.teacher_id != current_user.id:
        flash("Access denied.", "error")
        return redirect(url_for("teacher_dashboard"))

    questions = quiz.questions.all()
    return render_template("teacher/quiz-builder.html", quiz=quiz, questions=questions)


@app.route("/teacher/quiz/<int:quiz_id>/question", methods=["POST"])
@login_required
@teacher_required
def add_question(quiz_id):
    quiz = Quiz.query.get_or_404(quiz_id)
    if quiz.teacher_id != current_user.id:
        return jsonify({"error": "Access denied"}), 403

    data = request.get_json()

    question = Question(
        quiz_id=quiz_id,
        question_type=data.get("question_type", "multiple_choice"),
        content=json.dumps(data.get("content", {})),
        correct_answer=json.dumps(data.get("correct_answer")),
        points=data.get("points", 1),
        difficulty_level=data.get("difficulty_level", 3),
        concept_tags=json.dumps(data.get("concept_tags", [])),
        hints=json.dumps(data.get("hints", [])),
        resource_url=data.get("resource_url"),
        resource_title=data.get("resource_title"),
        misconceptions=json.dumps(data.get("misconceptions", [])),
        order_index=data.get("order_index", quiz.questions.count()),
    )
    db.session.add(question)
    db.session.commit()

    return jsonify({"id": question.id, "success": True})


@app.route(
    "/teacher/quiz/<int:quiz_id>/question/<int:question_id>", methods=["PUT", "DELETE"]
)
@login_required
@teacher_required
def manage_question(quiz_id, question_id):
    quiz = Quiz.query.get_or_404(quiz_id)
    if quiz.teacher_id != current_user.id:
        return jsonify({"error": "Access denied"}), 403

    question = Question.query.get_or_404(question_id)
    if question.quiz_id != quiz_id:
        return jsonify({"error": "Question not in this quiz"}), 400

    if request.method == "DELETE":
        try:
            # Delete related responses first to avoid foreign key constraint
            from models import QuestionResponse

            QuestionResponse.query.filter_by(question_id=question_id).delete()
            db.session.delete(question)
            db.session.commit()
            return jsonify({"success": True})
        except Exception as e:
            db.session.rollback()
            logger.error(f"Error deleting question: {e}")
            return jsonify({"error": "Failed to delete question"}), 500

    if request.method == "PUT":
        data = request.get_json()
        if "content" in data:
            question.content = json.dumps(data["content"])
        if "correct_answer" in data:
            question.correct_answer = json.dumps(data["correct_answer"])
        if "points" in data:
            question.points = data["points"]
        if "difficulty_level" in data:
            question.difficulty_level = data["difficulty_level"]
        if "concept_tags" in data:
            question.concept_tags = json.dumps(data["concept_tags"])
        if "hints" in data:
            question.hints = json.dumps(data["hints"])
        if "resource_url" in data:
            question.resource_url = data["resource_url"]
        if "resource_title" in data:
            question.resource_title = data["resource_title"]
        if "misconceptions" in data:
            question.misconceptions = json.dumps(data["misconceptions"])
        if "order_index" in data:
            question.order_index = data["order_index"]

        db.session.commit()
        return jsonify({"success": True})


@app.route("/teacher/quiz/<int:quiz_id>/publish", methods=["POST"])
@login_required
@teacher_required
def publish_quiz(quiz_id):
    quiz = Quiz.query.get_or_404(quiz_id)
    if quiz.teacher_id != current_user.id:
        return jsonify({"error": "Access denied"}), 403

    quiz.is_published = not quiz.is_published
    db.session.commit()

    return jsonify({"published": quiz.is_published})


@app.route("/teacher/quiz/<int:quiz_id>/delete", methods=["POST"])
@login_required
@teacher_required
def delete_quiz(quiz_id):
    """Soft delete a quiz."""
    quiz = Quiz.query.get_or_404(quiz_id)
    if quiz.teacher_id != current_user.id:
        if request.is_json:
            return jsonify({"error": "Access denied"}), 403
        flash("Access denied.", "error")
        return redirect(url_for("teacher_dashboard"))

    # Soft delete the quiz
    quiz.soft_delete(deleted_by_id=current_user.id)

    # Also soft delete all questions in this quiz
    for question in quiz.questions:
        question.soft_delete(deleted_by_id=current_user.id)

    db.session.commit()

    # Log the action
    AuditLog.log(
        table_name="quizzes",
        record_id=quiz_id,
        action="delete",
        user_id=current_user.id,
        user_name=current_user.name,
        changes={"title": quiz.title},
    )
    db.session.commit()

    if request.is_json:
        return jsonify({"success": True, "message": "Quiz deleted successfully"})

    flash(f'Quiz "{quiz.title}" has been deleted.', "success")
    return redirect(url_for("teacher_dashboard"))


@app.route("/teacher/quiz/<int:quiz_id>/analytics")
@login_required
@teacher_required
def quiz_analytics(quiz_id):
    quiz = Quiz.query.get_or_404(quiz_id)
    if quiz.teacher_id != current_user.id:
        flash("Access denied.", "error")
        return redirect(url_for("teacher_dashboard"))

    attempts = quiz.attempts.all()
    return render_template("teacher/quiz-analytics.html", quiz=quiz, attempts=attempts)


@app.route("/teacher/student/<int:student_id>/profile")
@login_required
@teacher_required
def student_profile(student_id):
    student = User.query.get_or_404(student_id)
    if not student.is_student():
        flash("User is not a student.", "error")
        return redirect(url_for("teacher_dashboard"))

    # Get all attempts by this student for quizzes by this teacher
    attempts = (
        QuizAttempt.query.join(Quiz)
        .filter(
            QuizAttempt.student_id == student_id, Quiz.teacher_id == current_user.id
        )
        .order_by(QuizAttempt.started_at.desc())
        .all()
    )

    # Get concept mastery data
    mastery_data = ConceptMastery.query.filter_by(student_id=student_id).all()

    # Get behavior events
    behavior_events = (
        BehaviorEvent.query.join(QuizAttempt)
        .join(Quiz)
        .filter(
            QuizAttempt.student_id == student_id, Quiz.teacher_id == current_user.id
        )
        .order_by(BehaviorEvent.timestamp.desc())
        .limit(100)
        .all()
    )

    # Get classroom behavior data (ICAN Ontology integration)
    classroom_summary = None
    classroom_correlation = None
    try:
        integration = get_classroom_integration()
        classroom_summary = integration.get_behavior_summary(student_id)
        if classroom_summary and classroom_summary.get("total_sessions", 0) > 0:
            classroom_correlation = integration.get_student_correlation(student_id)
    except Exception as e:
        logger.warning(f"Failed to load classroom behavior data: {e}")

    return render_template(
        "teacher/student-profile.html",
        student=student,
        attempts=attempts,
        mastery_data=mastery_data,
        behavior_events=behavior_events,
        classroom_summary=classroom_summary,
        classroom_correlation=classroom_correlation,
    )


@app.route("/teacher/normalize-concepts", methods=["POST"])
@login_required
@teacher_required
def normalize_concepts():
    """Normalize all concept tags to title case and merge duplicates."""
    try:
        from sqlalchemy import func
        from collections import defaultdict

        # Get all concept mastery entries
        all_mastery = ConceptMastery.query.all()

        # Group by student_id and normalized tag
        grouped = defaultdict(list)
        for m in all_mastery:
            normalized = normalize_concept_tag(m.concept_tag)
            key = (m.student_id, normalized)
            grouped[key].append(m)

        merged_count = 0
        updated_count = 0

        for (student_id, normalized_tag), entries in grouped.items():
            if len(entries) > 1:
                # Merge duplicates - sum up correct/total counts
                total_correct = sum(e.correct_count for e in entries)
                total_count = sum(e.total_count for e in entries)

                # Keep the first entry and update it
                primary = entries[0]
                primary.concept_tag = normalized_tag
                primary.correct_count = total_correct
                primary.total_count = total_count
                primary.mastery_score = (
                    total_correct / total_count if total_count > 0 else 0
                )

                # Delete the other entries
                for duplicate in entries[1:]:
                    db.session.delete(duplicate)
                    merged_count += 1

                updated_count += 1
            elif entries[0].concept_tag != normalized_tag:
                # Just update the case
                entries[0].concept_tag = normalized_tag
                updated_count += 1

        db.session.commit()
        flash(
            f"Normalized concept tags. Updated: {updated_count}, Merged duplicates: {merged_count}",
            "success",
        )
    except Exception as e:
        db.session.rollback()
        flash(f"Error normalizing concepts: {str(e)}", "danger")
        logger.error(f"Error normalizing concepts: {e}")

    return redirect(url_for("teacher_statistics"))


@app.route("/teacher/statistics")
@login_required
@teacher_required
def teacher_statistics():
    from collections import defaultdict
    from sqlalchemy import func

    # Get all classes taught by this teacher
    classes = current_user.taught_classes.all()

    # Get all students in teacher's classes
    student_ids = set()
    for c in classes:
        for enrollment in c.enrollments:
            student_ids.add(enrollment.student_id)

    students = User.query.filter(User.id.in_(student_ids)).all() if student_ids else []

    # Get all quizzes by this teacher
    quizzes = Quiz.query.filter_by(teacher_id=current_user.id).all()
    quiz_ids = [q.id for q in quizzes]

    # Aggregate concept mastery across all students with per-student details
    concept_stats = defaultdict(
        lambda: {"correct": 0, "total": 0, "students": [], "student_ids": set()}
    )

    # Create a student lookup dict
    student_lookup = {s.id: s for s in students}

    for student_id in student_ids:
        mastery_records = ConceptMastery.query.filter_by(student_id=student_id).all()
        for m in mastery_records:
            concept_stats[m.concept_tag]["correct"] += m.correct_count
            concept_stats[m.concept_tag]["total"] += m.total_count
            if student_id not in concept_stats[m.concept_tag]["student_ids"]:
                concept_stats[m.concept_tag]["student_ids"].add(student_id)
                student = student_lookup.get(student_id)
                if student:
                    student_mastery = (
                        (m.correct_count / m.total_count * 100)
                        if m.total_count > 0
                        else 0
                    )
                    concept_stats[m.concept_tag]["students"].append(
                        {
                            "id": student_id,
                            "name": student.name,
                            "mastery": round(student_mastery, 1),
                            "correct": m.correct_count,
                            "total": m.total_count,
                        }
                    )

    # Calculate mastery percentages and categorize
    strong_concepts = []
    weak_concepts = []
    medium_concepts = []

    for concept, stats in concept_stats.items():
        if stats["total"] > 0:
            mastery = stats["correct"] / stats["total"]
            # Sort students by mastery for this concept
            sorted_students = sorted(stats["students"], key=lambda x: x["mastery"])
            concept_data = {
                "name": concept,
                "mastery": round(mastery * 100, 1),
                "correct": stats["correct"],
                "total": stats["total"],
                "student_count": len(stats["students"]),
                "students": sorted_students,
                "struggling_students": [
                    s for s in sorted_students if s["mastery"] < 50
                ],
                "excelling_students": [
                    s for s in sorted_students if s["mastery"] >= 80
                ],
            }
            if mastery >= 0.8:
                strong_concepts.append(concept_data)
            elif mastery < 0.5:
                weak_concepts.append(concept_data)
            else:
                medium_concepts.append(concept_data)

    # Sort by mastery
    strong_concepts.sort(key=lambda x: x["mastery"], reverse=True)
    weak_concepts.sort(key=lambda x: x["mastery"])
    medium_concepts.sort(key=lambda x: x["mastery"], reverse=True)

    # Get question-level statistics
    question_stats = []
    for quiz in quizzes:
        for question in quiz.questions:
            responses = question.responses.all()
            total = len(responses) if responses else 0
            if total > 0:
                correct = len([r for r in responses if r.is_correct])
                avg_time = sum(r.time_spent_seconds or 0 for r in responses) / total
                hints_used = sum(r.hints_used or 0 for r in responses)

                content = question.get_content() or {}
                question_stats.append(
                    {
                        "quiz": quiz.title,
                        "question": content.get(
                            "question", content.get("title", "Question")
                        )[:50],
                        "type": question.question_type,
                        "correct_rate": round(correct / total * 100, 1),
                        "avg_time": round(avg_time, 1),
                        "hints_used": hints_used,
                        "attempts": total,
                        "difficulty": question.difficulty_level or 1,
                        "concepts": question.get_concept_tags() or [],
                    }
                )

    # Sort questions by difficulty (lowest correct rate = hardest for students)
    hardest_questions = sorted(question_stats, key=lambda x: x["correct_rate"])[:10]
    easiest_questions = sorted(
        question_stats, key=lambda x: x["correct_rate"], reverse=True
    )[:10]

    # Per-student performance summary
    student_performance = []
    for student in students:
        attempts = QuizAttempt.query.filter(
            QuizAttempt.student_id == student.id,
            QuizAttempt.quiz_id.in_(quiz_ids),
            QuizAttempt.status == "completed",
        ).all()

        if attempts:
            total_score = sum(a.score or 0 for a in attempts)
            total_max = sum(a.max_score or 0 for a in attempts)
            avg_score = (total_score / total_max * 100) if total_max > 0 else 0

            # Get student's weak concepts
            student_mastery = ConceptMastery.query.filter_by(
                student_id=student.id
            ).all()
            weak = [m.concept_tag for m in student_mastery if m.mastery_score < 0.5]
            strong = [m.concept_tag for m in student_mastery if m.mastery_score >= 0.8]

            student_performance.append(
                {
                    "id": student.id,
                    "name": student.name,
                    "email": student.email,
                    "attempts": len(attempts),
                    "avg_score": round(avg_score, 1),
                    "weak_concepts": weak[:3],
                    "strong_concepts": strong[:3],
                }
            )

    # Sort by average score
    student_performance.sort(key=lambda x: x["avg_score"])

    # Behavior statistics
    behavior_stats = {
        "total_hints": 0,
        "total_retries": 0,
        "avg_time_per_question": 0,
        "focus_lost_events": 0,
    }

    all_responses = (
        QuestionResponse.query.join(QuizAttempt)
        .filter(QuizAttempt.quiz_id.in_(quiz_ids))
        .all()
    )

    response_count = len(all_responses) if all_responses else 0
    if response_count > 0:
        behavior_stats["total_hints"] = sum(r.hints_used or 0 for r in all_responses)
        behavior_stats["total_retries"] = sum(r.retry_count or 0 for r in all_responses)
        total_time = sum(r.time_spent_seconds or 0 for r in all_responses)
        behavior_stats["avg_time_per_question"] = round(total_time / response_count, 1)

    behavior_events = (
        BehaviorEvent.query.join(QuizAttempt)
        .filter(QuizAttempt.quiz_id.in_(quiz_ids))
        .all()
    )
    behavior_stats["focus_lost_events"] = len(
        [e for e in behavior_events if e.event_type == "focus_lost"]
    )

    return render_template(
        "teacher/statistics.html",
        classes=classes,
        students=students,
        strong_concepts=strong_concepts,
        weak_concepts=weak_concepts,
        medium_concepts=medium_concepts,
        hardest_questions=hardest_questions,
        easiest_questions=easiest_questions,
        student_performance=student_performance,
        behavior_stats=behavior_stats,
    )


# ==================== STUDENT ROUTES ====================


@app.route("/student/dashboard")
@login_required
@student_required
def student_dashboard():
    enrollments = current_user.enrollments.all()
    classes = [e.class_ for e in enrollments]

    # Get available quizzes from enrolled classes
    available_quizzes = Quiz.query.filter(
        Quiz.class_id.in_([c.id for c in classes]), Quiz.is_published == True
    ).all()

    recent_attempts = (
        current_user.quiz_attempts.order_by(QuizAttempt.started_at.desc())
        .limit(10)
        .all()
    )

    # Get IDs of quizzes the student has completed
    completed_quiz_ids = set(
        a.quiz_id
        for a in QuizAttempt.query.filter_by(
            student_id=current_user.id, status="completed"
        ).all()
    )

    return render_template(
        "student/dashboard.html",
        classes=classes,
        available_quizzes=available_quizzes,
        recent_attempts=recent_attempts,
        completed_quiz_ids=completed_quiz_ids,
    )


@app.route("/student/class/<int:class_id>")
@login_required
@student_required
def student_class_view(class_id):
    """View a specific class with its quizzes and student's progress."""
    # Verify student is enrolled in this class
    enrollment = ClassEnrollment.query.filter_by(
        class_id=class_id, student_id=current_user.id
    ).first()

    if not enrollment:
        flash("You are not enrolled in this class.", "error")
        return redirect(url_for("student_dashboard"))

    class_ = Class.query.get_or_404(class_id)

    # Get quizzes for this class only
    quizzes = Quiz.query.filter_by(class_id=class_id, is_published=True).all()

    # Get student's attempts for quizzes in this class
    quiz_ids = [q.id for q in quizzes]
    attempts = (
        QuizAttempt.query.filter(
            QuizAttempt.student_id == current_user.id, QuizAttempt.quiz_id.in_(quiz_ids)
        )
        .order_by(QuizAttempt.started_at.desc())
        .all()
    )

    # Calculate progress per quiz
    quiz_progress = {}
    for quiz in quizzes:
        quiz_attempts = [a for a in attempts if a.quiz_id == quiz.id]
        completed = [a for a in quiz_attempts if a.status == "completed"]
        best_score = max(
            [a.score / a.max_score * 100 if a.max_score else 0 for a in completed],
            default=0,
        )
        quiz_progress[quiz.id] = {
            "attempts": len(quiz_attempts),
            "completed": len(completed),
            "best_score": round(best_score, 1),
        }

    # Get concept mastery for this class
    from utils.behavior_tracker import BehaviorTracker

    concept_mastery = BehaviorTracker.get_class_concept_mastery(
        current_user.id, class_id
    )

    return render_template(
        "student/class-view.html",
        class_=class_,
        quizzes=quizzes,
        attempts=attempts,
        quiz_progress=quiz_progress,
        concept_mastery=concept_mastery,
    )


@app.route("/student/join-class", methods=["POST"])
@login_required
@student_required
def join_class():
    join_code = request.form.get("join_code", "").strip().upper()

    class_ = Class.query.filter_by(join_code=join_code).first()
    if not class_:
        flash("Invalid join code.", "error")
        return redirect(url_for("student_dashboard"))

    existing = ClassEnrollment.query.filter_by(
        class_id=class_.id, student_id=current_user.id
    ).first()

    if existing:
        flash("You are already enrolled in this class.", "info")
        return redirect(url_for("student_dashboard"))

    enrollment = ClassEnrollment(class_id=class_.id, student_id=current_user.id)
    db.session.add(enrollment)
    db.session.commit()

    flash(f"Successfully joined {class_.name}!", "success")
    return redirect(url_for("student_dashboard"))


@app.route("/student/quiz/<int:quiz_id>/start", methods=["POST"])
@login_required
@student_required
def start_quiz(quiz_id):
    quiz = Quiz.query.get_or_404(quiz_id)

    if not quiz.is_published:
        flash("This quiz is not available.", "error")
        return redirect(url_for("student_dashboard"))

    # Check for existing in-progress attempt
    existing = QuizAttempt.query.filter_by(
        quiz_id=quiz_id, student_id=current_user.id, status="in_progress"
    ).first()

    if existing:
        return redirect(url_for("take_quiz", attempt_id=existing.id))

    # Check retry limit
    if quiz.max_retries:
        attempt_count = (
            QuizAttempt.query.filter_by(quiz_id=quiz_id, student_id=current_user.id)
            .filter(QuizAttempt.status.in_(["completed", "timed_out"]))
            .count()
        )

        if attempt_count >= quiz.max_retries:
            flash("You have reached the maximum number of attempts.", "error")
            return redirect(url_for("student_dashboard"))

    attempt = QuizAttempt(
        quiz_id=quiz_id,
        student_id=current_user.id,
        current_difficulty=3.0 if quiz.quiz_type == "adaptive" else None,
    )
    db.session.add(attempt)
    db.session.commit()

    return redirect(url_for("take_quiz", attempt_id=attempt.id))


@app.route("/student/quiz/attempt/<int:attempt_id>")
@login_required
@student_required
def take_quiz(attempt_id):
    attempt = QuizAttempt.query.get_or_404(attempt_id)

    if attempt.student_id != current_user.id:
        flash("Access denied.", "error")
        return redirect(url_for("student_dashboard"))

    if attempt.status != "in_progress":
        flash("This quiz attempt is already completed.", "info")
        return redirect(url_for("view_attempt", attempt_id=attempt_id))

    quiz = attempt.quiz
    # Get non-deleted questions only
    questions = (
        Question.query.filter(
            Question.quiz_id == quiz.id, Question.deleted_at.is_(None)
        )
        .order_by(Question.order_index)
        .all()
    )

    # Prepare questions data for frontend
    questions_data = []
    for q in questions:
        content = q.get_content()
        # Ensure options are included for image_choice
        q_data = {
            "id": q.id,
            "type": q.question_type,
            "content": content,
            "points": q.points,
            "difficulty": q.difficulty_level,
            "hints": q.get_hints() if quiz.show_hints else [],
        }
        questions_data.append(q_data)

    return render_template(
        "student/take-quiz.html", attempt=attempt, quiz=quiz, questions=questions_data
    )


@app.route("/student/quiz/attempt/<int:attempt_id>/result")
@login_required
@student_required
def view_attempt(attempt_id):
    try:
        attempt = QuizAttempt.query.get_or_404(attempt_id)

        if attempt.student_id != current_user.id:
            flash("Access denied.", "error")
            return redirect(url_for("student_dashboard"))

        # Check if quiz still exists
        if not attempt.quiz:
            flash("Quiz no longer available.", "error")
            return redirect(url_for("student_dashboard"))

        responses = attempt.responses.all()
        # Count attempts for retry display
        attempt_count = QuizAttempt.query.filter_by(
            quiz_id=attempt.quiz_id, student_id=current_user.id
        ).count()
        return render_template(
            "student/quiz-result.html",
            attempt=attempt,
            responses=responses,
            attempt_count=attempt_count,
        )
    except Exception as e:
        logger.error(f"Error viewing attempt {attempt_id}: {e}")
        flash("Error loading quiz results.", "error")
        return redirect(url_for("student_dashboard"))


@app.route("/student/progress")
@login_required
@student_required
def student_progress():
    from utils.behavior_tracker import BehaviorTracker
    from collections import defaultdict

    # Get learning profile
    profile = BehaviorTracker.get_student_profile(current_user.id)

    # Get concept mastery
    mastery_data = ConceptMastery.query.filter_by(student_id=current_user.id).all()

    # Get all attempts
    attempts = current_user.quiz_attempts.order_by(QuizAttempt.started_at.desc()).all()

    # Calculate performance by quiz type/category
    quiz_type_stats = defaultdict(
        lambda: {"attempts": 0, "total_score": 0, "total_max": 0, "completed": 0}
    )

    for attempt in attempts:
        if attempt.status == "completed":
            quiz_type = attempt.quiz.quiz_type
            quiz_type_stats[quiz_type]["attempts"] += 1
            quiz_type_stats[quiz_type]["completed"] += 1
            quiz_type_stats[quiz_type]["total_score"] += attempt.score or 0
            quiz_type_stats[quiz_type]["total_max"] += attempt.max_score or 0

    # Convert to list with percentages
    quiz_type_performance = []
    for quiz_type, stats in quiz_type_stats.items():
        if stats["total_max"] > 0:
            accuracy = (stats["total_score"] / stats["total_max"]) * 100
        else:
            accuracy = 0
        quiz_type_performance.append(
            {
                "type": quiz_type,
                "attempts": stats["attempts"],
                "accuracy": round(accuracy, 1),
                "total_score": stats["total_score"],
                "total_max": stats["total_max"],
            }
        )

    # Sort by accuracy
    quiz_type_performance.sort(key=lambda x: x["accuracy"], reverse=True)

    # Generate learning path recommendations
    recommendations = []

    # 1. Identify weak concepts to focus on
    weak_concepts = [
        m for m in mastery_data if m.mastery_score < 0.5 and m.total_count >= 2
    ]
    weak_concepts.sort(key=lambda x: x.mastery_score)

    for concept in weak_concepts[:3]:
        # Find quizzes with questions covering this concept
        related_quizzes = (
            Quiz.query.join(Question)
            .filter(
                Question.concept_tags.like(f"%{concept.concept_tag}%"),
                Quiz.is_published == True,
            )
            .distinct()
            .limit(2)
            .all()
        )

        recommendations.append(
            {
                "type": "concept_focus",
                "title": f"Practice: {concept.concept_tag}",
                "description": f"Your mastery is {concept.mastery_score * 100:.0f}%. Keep practicing this concept.",
                "quizzes": related_quizzes,
                "priority": "high" if concept.mastery_score < 0.3 else "medium",
            }
        )

    # 2. Suggest difficulty adjustment
    overall_accuracy = profile.get("problem_solving", {}).get("accuracy", 0.5)
    if overall_accuracy > 0.8:
        recommendations.append(
            {
                "type": "difficulty",
                "title": "Ready for a Challenge!",
                "description": f"You're scoring {overall_accuracy * 100:.0f}%. Try harder quizzes to keep growing.",
                "priority": "low",
            }
        )
    elif overall_accuracy < 0.4:
        recommendations.append(
            {
                "type": "difficulty",
                "title": "Build Your Foundation",
                "description": "Focus on easier questions to build confidence before advancing.",
                "priority": "high",
            }
        )

    # 3. Suggest quizzes to retry based on low scores
    low_score_attempts = [
        a
        for a in attempts
        if a.status == "completed"
        and a.max_score
        and a.max_score > 0
        and (a.score or 0) / a.max_score < 0.6
    ][:3]
    for attempt in low_score_attempts:
        if attempt.quiz.allow_retries:
            recommendations.append(
                {
                    "type": "retry",
                    "title": f"Retry: {attempt.quiz.title}",
                    "description": f"You scored {(attempt.score or 0) / attempt.max_score * 100:.0f}%. Try again to improve!",
                    "quiz": attempt.quiz,
                    "priority": "medium",
                }
            )

    # Sort by priority
    priority_order = {"high": 0, "medium": 1, "low": 2}
    recommendations.sort(key=lambda x: priority_order.get(x.get("priority", "low"), 2))

    return render_template(
        "student/progress.html",
        profile=profile,
        mastery_data=mastery_data,
        attempts=attempts,
        quiz_type_performance=quiz_type_performance,
        recommendations=recommendations[:5],
    )


# ==================== API ROUTES ====================


@app.route("/api/quiz/submit-answer", methods=["POST"])
@login_required
@student_required
@quiz_submit_rate_limit
def submit_answer():
    try:
        data = request.get_json()
        if not data:
            return jsonify({"error": "No data provided"}), 400

        attempt_id = data.get("attempt_id")
        question_id = data.get("question_id")
        answer = data.get("answer")
        time_spent = data.get("time_spent", 0)

        if not attempt_id or not question_id:
            return jsonify({"error": "Missing attempt_id or question_id"}), 400

        attempt = QuizAttempt.query.get(attempt_id)
        if not attempt:
            return jsonify({"error": "Attempt not found"}), 404
        if attempt.student_id != current_user.id or attempt.status != "in_progress":
            return jsonify({"error": "Invalid attempt"}), 400

        question = Question.query.get(question_id)
        if not question:
            return jsonify({"error": "Question not found"}), 404

        # Check existing response or create new
        response = QuestionResponse.query.filter_by(
            attempt_id=attempt_id, question_id=question_id
        ).first()

        if not response:
            response = QuestionResponse(
                attempt_id=attempt_id,
                question_id=question_id,
                started_at=datetime.utcnow(),
            )
            db.session.add(response)

        # Update response
        response.set_student_answer(answer)
        response.time_spent_seconds = time_spent
        response.submitted_at = datetime.utcnow()

        # Check correctness
        correct_answer = question.get_correct_answer()
        is_correct = check_answer(answer, correct_answer, question.question_type)
        response.is_correct = is_correct

        # Calculate points (hints are tracked for reporting but don't reduce points)
        points = question.points or 1
        response.points_earned = points if is_correct else 0
        # Note: hints_used is tracked in response for interviewer reports

        # Update concept mastery
        concept_tags = question.get_concept_tags() or []
        for tag in concept_tags:
            update_concept_mastery(current_user.id, tag, is_correct)

        # For adaptive quizzes, adjust difficulty
        if attempt.quiz and attempt.quiz.quiz_type == "adaptive":
            if is_correct:
                attempt.current_difficulty = min(
                    5, (attempt.current_difficulty or 1) + 0.5
                )
            else:
                attempt.current_difficulty = max(
                    1, (attempt.current_difficulty or 1) - 0.75
                )

        db.session.commit()

        return jsonify(
            {
                "is_correct": is_correct,
                "points_earned": response.points_earned,
                "correct_answer": correct_answer if not is_correct else None,
            }
        )
    except Exception as e:
        logger.error(f"Error submitting answer: {e}")
        db.session.rollback()
        return jsonify({"error": "Failed to submit answer"}), 500


@app.route("/api/quiz/complete", methods=["POST"])
@login_required
@student_required
def complete_quiz():
    try:
        data = request.get_json()
        if not data:
            return jsonify({"error": "No data provided"}), 400

        attempt_id = data.get("attempt_id")
        if not attempt_id:
            return jsonify({"error": "Missing attempt_id"}), 400

        attempt = QuizAttempt.query.get(attempt_id)
        if not attempt:
            return jsonify({"error": "Attempt not found"}), 404
        if attempt.student_id != current_user.id:
            return jsonify({"error": "Access denied"}), 403

        attempt.status = "completed"
        attempt.completed_at = datetime.utcnow()
        attempt.calculate_score()

        db.session.commit()

        score = attempt.score or 0
        max_score = attempt.max_score or 0
        percentage = (score / max_score * 100) if max_score > 0 else 0

        return jsonify(
            {"score": score, "max_score": max_score, "percentage": round(percentage, 1)}
        )
    except Exception as e:
        logger.error(f"Error completing quiz: {e}")
        db.session.rollback()
        return jsonify({"error": "Failed to complete quiz"}), 500


@app.route("/api/behavior/event", methods=["POST"])
@login_required
def log_behavior_event():
    """Log student behavior events during quiz taking."""
    try:
        data = request.get_json()
        if not data:
            return jsonify({"error": "No data provided"}), 400

        event_type = data.get("event_type")
        if not event_type:
            return jsonify({"error": "Missing event_type"}), 400

        # Verify the attempt belongs to the current user
        attempt_id = data.get("attempt_id")
        if attempt_id:
            attempt = QuizAttempt.query.get(attempt_id)
            if not attempt or attempt.student_id != current_user.id:
                return jsonify({"error": "Invalid attempt"}), 403

        event = BehaviorEvent(
            attempt_id=attempt_id,
            question_id=data.get("question_id"),
            event_type=event_type,
            event_data=json.dumps(data.get("event_data", {})),
        )
        db.session.add(event)
        db.session.commit()

        return jsonify({"success": True})
    except Exception as e:
        logger.error(f"Error logging behavior event: {e}")
        db.session.rollback()
        return jsonify(
            {"success": False}
        ), 200  # Don't fail the quiz for logging errors


@app.route("/api/quiz/hint", methods=["POST"])
@login_required
@student_required
@hint_rate_limit
def request_hint():
    data = request.get_json()
    attempt_id = data.get("attempt_id")
    question_id = data.get("question_id")

    if not attempt_id or not question_id:
        return jsonify({"error": "Missing parameters"}), 400

    attempt = QuizAttempt.query.get(attempt_id)
    if not attempt:
        return jsonify({"error": "Attempt not found"}), 404
    if attempt.student_id != current_user.id:
        return jsonify({"error": "Access denied"}), 403

    if not attempt.quiz.show_hints:
        return jsonify({"error": "Hints not available"}), 400

    question = Question.query.get(question_id)
    if not question:
        return jsonify({"error": "Question not found"}), 404

    hints = question.get_hints()

    # If no hints available for this question, provide a generic hint
    if not hints or len(hints) == 0:
        hints = [
            "Take your time and read the question carefully.",
            "Think about what you already know about this topic.",
            "Try to eliminate options that are clearly incorrect.",
            "Consider the context and key words in the question.",
        ]

    # Get or create response to track hints (for reporting only)
    response = QuestionResponse.query.filter_by(
        attempt_id=attempt_id, question_id=question_id
    ).first()

    if not response:
        response = QuestionResponse(
            attempt_id=attempt_id,
            question_id=question_id,
            started_at=datetime.utcnow(),
            hints_used=0,
        )
        db.session.add(response)

    # Track hint usage (unlimited hints - cycle through available ones)
    response.hints_used = (response.hints_used or 0) + 1

    # Cycle through hints (unlimited)
    hint_index = (response.hints_used - 1) % len(hints)

    # Log behavior event for reporting
    event = BehaviorEvent(
        attempt_id=attempt_id,
        question_id=question_id,
        event_type="hint_requested",
        event_data=json.dumps({"hint_number": response.hints_used}),
    )
    db.session.add(event)
    db.session.commit()

    return jsonify({"hint": hints[hint_index], "success": True})


# ==================== IMAGE UPLOAD API ====================

ALLOWED_IMAGE_EXTENSIONS = {"png", "jpg", "jpeg", "gif", "webp"}
MAX_IMAGE_SIZE = 10 * 1024 * 1024  # 10MB


def allowed_image_file(filename):
    return (
        "." in filename
        and filename.rsplit(".", 1)[1].lower() in ALLOWED_IMAGE_EXTENSIONS
    )


@app.route("/api/image/upload", methods=["POST"])
@login_required
@teacher_required
def upload_image():
    """Upload an image file for quiz questions."""
    import uuid
    from werkzeug.utils import secure_filename

    if "file" not in request.files:
        return jsonify({"error": "No file provided"}), 400

    file = request.files["file"]

    if file.filename == "":
        return jsonify({"error": "No file selected"}), 400

    if not allowed_image_file(file.filename):
        return jsonify(
            {
                "error": f"Invalid file type. Allowed: {', '.join(ALLOWED_IMAGE_EXTENSIONS)}"
            }
        ), 400

    # Check file size
    file.seek(0, 2)
    size = file.tell()
    file.seek(0)

    if size > MAX_IMAGE_SIZE:
        return jsonify(
            {
                "error": f"File too large. Maximum size: {MAX_IMAGE_SIZE // (1024 * 1024)}MB"
            }
        ), 400

    # Generate unique filename
    ext = file.filename.rsplit(".", 1)[1].lower()
    unique_filename = f"{uuid.uuid4().hex}.{ext}"

    # Save file
    upload_dir = os.path.join(app.root_path, "static", "uploads")
    os.makedirs(upload_dir, exist_ok=True)

    filepath = os.path.join(upload_dir, unique_filename)
    file.save(filepath)

    # Return the URL
    image_url = url_for(
        "static", filename=f"uploads/{unique_filename}", _external=False
    )

    return jsonify(
        {"success": True, "image_url": image_url, "filename": unique_filename}
    )


# ==================== IMAGE GENERATION API ====================


@app.route("/api/image/generate", methods=["POST"])
@login_required
@teacher_required
@csrf.exempt
@image_generation_rate_limit
def generate_image_api():
    """Generate an AI image for a quiz question."""
    data = request.get_json()

    prompt = data.get("prompt", "")
    topic = data.get("topic", "")
    question = data.get("question", "")
    style = data.get("style", "educational")

    if not prompt and not topic:
        return jsonify({"error": "Either prompt or topic is required"}), 400

    try:
        if prompt:
            # Use the provided prompt directly
            result = ImageGenerator.generate_image(prompt)
        else:
            # Build prompt from topic and question
            result = generate_quiz_image(topic, question, style)

        if result["success"]:
            return jsonify(
                {
                    "success": True,
                    "image_url": result["web_path"],
                    "prompt": result["prompt"],
                }
            )
        else:
            return jsonify(
                {
                    "success": False,
                    "error": result.get("error", "Image generation failed"),
                }
            ), 500

    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500


@app.route("/api/image/generate-for-question/<int:question_id>", methods=["POST"])
@login_required
@teacher_required
@csrf.exempt
def generate_image_for_question(question_id):
    """Generate an image for an existing question and update it."""
    question = Question.query.get_or_404(question_id)

    # Verify ownership
    if question.quiz.teacher_id != current_user.id:
        return jsonify({"error": "Access denied"}), 403

    data = request.get_json() or {}
    style = data.get("style", "educational")

    content = question.get_content()
    topic = data.get("topic", question.quiz.title)

    # Get or generate image prompt
    image_prompt = content.get("image_prompt", "")
    if not image_prompt:
        image_prompt = ImageGenerator.build_prompt(
            topic, content.get("question", ""), style
        )

    try:
        result = ImageGenerator.generate_image(image_prompt)

        if result["success"]:
            # Update question content with image path
            content["image_url"] = result["web_path"]
            content["image_prompt"] = image_prompt
            question.set_content(content)
            db.session.commit()

            return jsonify(
                {
                    "success": True,
                    "image_url": result["web_path"],
                    "question_id": question_id,
                }
            )
        else:
            return jsonify(
                {
                    "success": False,
                    "error": result.get("error", "Failed to generate image"),
                }
            ), 500

    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500


@app.route("/api/image/generate-batch", methods=["POST"])
@login_required
@teacher_required
@csrf.exempt
def generate_images_batch():
    """Generate images for multiple questions in a quiz."""
    data = request.get_json()
    quiz_id = data.get("quiz_id")
    style = data.get("style", "educational")

    if not quiz_id:
        return jsonify({"error": "quiz_id is required"}), 400

    quiz = Quiz.query.get_or_404(quiz_id)

    if quiz.teacher_id != current_user.id:
        return jsonify({"error": "Access denied"}), 403

    results = []
    questions = quiz.questions.all()

    for question in questions:
        content = question.get_content()

        # Skip if already has an image
        if content.get("image_url"):
            results.append(
                {
                    "question_id": question.id,
                    "skipped": True,
                    "reason": "Already has image",
                }
            )
            continue

        # Generate image
        image_prompt = content.get("image_prompt", "")
        if not image_prompt:
            image_prompt = ImageGenerator.build_prompt(
                quiz.title, content.get("question", ""), style
            )

        try:
            result = ImageGenerator.generate_image(image_prompt)

            if result["success"]:
                content["image_url"] = result["web_path"]
                content["image_prompt"] = image_prompt
                question.set_content(content)

                results.append(
                    {
                        "question_id": question.id,
                        "success": True,
                        "image_url": result["web_path"],
                    }
                )
            else:
                results.append(
                    {
                        "question_id": question.id,
                        "success": False,
                        "error": result.get("error"),
                    }
                )

        except Exception as e:
            results.append(
                {"question_id": question.id, "success": False, "error": str(e)}
            )

    db.session.commit()

    successful = len([r for r in results if r.get("success")])
    return jsonify(
        {"total": len(questions), "successful": successful, "results": results}
    )


@app.route("/api/image/styles", methods=["GET"])
@login_required
def get_image_styles():
    """Get available image generation styles."""
    styles = [
        {
            "id": "educational",
            "name": "Educational",
            "description": "Clear educational illustrations",
        },
        {
            "id": "diagram",
            "name": "Diagram",
            "description": "Labeled diagrams and infographics",
        },
        {
            "id": "realistic",
            "name": "Realistic",
            "description": "Realistic photographs",
        },
        {"id": "cartoon", "name": "Cartoon", "description": "Colorful cartoon style"},
        {
            "id": "historical",
            "name": "Historical",
            "description": "Vintage historical style",
        },
        {
            "id": "scientific",
            "name": "Scientific",
            "description": "Scientific diagrams",
        },
    ]
    return jsonify(styles)


# ==================== HELPER FUNCTIONS ====================


def normalize_text(value):
    """Normalize text for comparison (lowercase, strip, and collapse internal whitespace)."""
    if value is None:
        return ""
    # Convert to string, lowercase, strip outer whitespace, and collapse internal whitespace
    import re

    text = str(value).lower().strip()
    # Replace multiple whitespace characters with a single space
    text = re.sub(r"\s+", " ", text)
    return text


def find_option_index(correct_answer, options):
    """Find the index of a correct answer in options list. Returns (index, found)."""
    if not correct_answer or not options:
        return 0, False

    # If correct_answer is a number/index
    if isinstance(correct_answer, int):
        if 0 <= correct_answer < len(options):
            return correct_answer, True
        return 0, False

    if isinstance(correct_answer, str) and correct_answer.isdigit():
        idx = int(correct_answer)
        if 0 <= idx < len(options):
            return idx, True
        return 0, False

    # If correct_answer is text, find matching option
    if isinstance(correct_answer, str):
        correct_lower = normalize_text(correct_answer)
        for i, opt in enumerate(options):
            opt_lower = normalize_text(opt)
            if opt_lower == correct_lower:
                return i, True  # Exact match
            if correct_lower in opt_lower or opt_lower in correct_lower:
                return i, True  # Partial match

    return 0, False


def check_answer(student_answer, correct_answer, question_type):
    """Check if student answer matches correct answer."""
    try:
        if question_type == "multiple_choice":
            # Handle both int and string comparisons
            try:
                return int(student_answer) == int(correct_answer)
            except (ValueError, TypeError):
                return str(student_answer) == str(correct_answer)

        elif question_type == "true_false":
            # Normalize boolean comparison
            def to_bool(val):
                if isinstance(val, bool):
                    return val
                if isinstance(val, str):
                    return val.lower() in ["true", "yes", "1"]
                return bool(val)

            return to_bool(student_answer) == to_bool(correct_answer)

        elif question_type == "image_choice":
            # Handle both int and string comparisons
            try:
                return int(student_answer) == int(correct_answer)
            except (ValueError, TypeError):
                return str(student_answer) == str(correct_answer)

        elif question_type == "fill_blank":
            if not student_answer:
                return False
            student_str = normalize_text(student_answer)
            if isinstance(correct_answer, list):
                return student_str in [normalize_text(a) for a in correct_answer]
            return student_str == normalize_text(correct_answer)

        elif question_type == "short_answer":
            # Check if response contains required keywords
            if not student_answer or not correct_answer:
                return False
            answer_lower = str(student_answer).lower()
            if isinstance(correct_answer, list):
                # All keywords must be present
                return all(str(kw).lower() in answer_lower for kw in correct_answer)
            return str(correct_answer).lower() in answer_lower

        elif question_type == "matching":
            if not isinstance(student_answer, dict) or not isinstance(
                correct_answer, dict
            ):
                return False
            # Check all pairs match (case-insensitive)
            return all(
                normalize_text(student_answer.get(k, "")) == normalize_text(v)
                for k, v in correct_answer.items()
            )

        elif question_type == "ordering":
            # Check if order matches exactly - convert both to same type
            if not isinstance(student_answer, list) or not isinstance(
                correct_answer, list
            ):
                return False
            if len(student_answer) != len(correct_answer):
                return False
            # Convert both to strings for comparison
            student_normalized = [str(x) for x in student_answer]
            correct_normalized = [str(x) for x in correct_answer]
            return student_normalized == correct_normalized

        elif question_type == "image_label":
            # Check each label (case-insensitive)
            if not isinstance(student_answer, list) or not isinstance(
                correct_answer, list
            ):
                return False
            if len(student_answer) != len(correct_answer):
                return False
            return all(
                normalize_text(s) == normalize_text(c)
                for s, c in zip(student_answer, correct_answer)
            )

        elif question_type == "image_hotspot":
            # Check if click is within circular radius of target
            if not isinstance(student_answer, dict) or not isinstance(
                correct_answer, dict
            ):
                return False
            try:
                import math

                x_diff = float(student_answer.get("x", 0)) - float(
                    correct_answer.get("x", 0)
                )
                y_diff = float(student_answer.get("y", 0)) - float(
                    correct_answer.get("y", 0)
                )
                # Calculate Euclidean distance
                distance = math.sqrt(x_diff**2 + y_diff**2)
                # Tolerance is now the radius of the circular area
                radius = float(correct_answer.get("tolerance", 15))
                return distance <= radius
            except (ValueError, TypeError):
                return False

        elif question_type == "step_problem":
            # For step problems, check each step
            if isinstance(student_answer, dict) and isinstance(correct_answer, dict):
                steps = student_answer.get("steps", {})
                return all(
                    normalize_text(steps.get(k, "")) == normalize_text(v)
                    for k, v in correct_answer.items()
                )
            return False

        # Default comparison
        return str(student_answer) == str(correct_answer)
    except (TypeError, ValueError, AttributeError) as e:
        logger.warning(f"Error checking answer: {e}")
        return False


def normalize_concept_tag(tag):
    """Normalize concept tag to title case for consistent matching."""
    if not tag:
        return tag
    return tag.strip().title()


def update_concept_mastery(student_id, concept_tag, is_correct):
    """Update concept mastery for a student."""
    try:
        if not concept_tag:
            return

        # Normalize the concept tag to title case
        normalized_tag = normalize_concept_tag(concept_tag)

        mastery = ConceptMastery.query.filter_by(
            student_id=student_id, concept_tag=normalized_tag
        ).first()

        if not mastery:
            mastery = ConceptMastery(student_id=student_id, concept_tag=normalized_tag)
            db.session.add(mastery)

        mastery.update_mastery(is_correct)
    except Exception as e:
        logger.warning(f"Error updating concept mastery: {e}")


# ==================== REFERENCE IMAGES API ====================


@app.route("/api/reference-images/categories", methods=["GET"])
@login_required
def get_reference_categories():
    """Get available reference image categories."""
    from utils.reference_images import get_available_categories

    return jsonify({"categories": get_available_categories()})


@app.route("/api/reference-images/<category>", methods=["GET"])
@login_required
def get_reference_images(category):
    """Get reference images for a specific category."""
    from utils.reference_images import REFERENCE_IMAGES

    if category in REFERENCE_IMAGES:
        images = [{"key": k, **v} for k, v in REFERENCE_IMAGES[category].items()]
        return jsonify({"images": images})
    return jsonify({"images": [], "error": "Category not found"}), 404


# ==================== AI QUIZ GENERATION ====================


@app.route("/api/ai/generate-quiz", methods=["POST"])
@login_required
@teacher_required
@csrf.exempt
@ai_generation_rate_limit
def generate_quiz_ai():
    """Generate quiz questions using AI (Ollama HTTP API)."""
    import requests as http_requests
    import re
    from utils.reference_images import (
        get_reference_images_for_topic,
        create_image_question_from_reference,
        REFERENCE_IMAGES,
    )
    import random

    data = request.get_json()
    topic = data.get("topic", "")
    num_questions = min(int(data.get("num_questions", 5)), 10)  # Max 10 questions
    question_types = data.get("question_types", ["multiple_choice"])
    difficulty = data.get("difficulty", 3)
    concepts = data.get("concepts", [])
    use_reference_images = data.get("use_reference_images", False)
    reference_categories = data.get("reference_categories", [])
    reference_image_count = min(
        int(data.get("reference_image_count", 2)), 5
    )  # Max 5 image questions

    if not topic:
        return jsonify({"error": "Topic is required"}), 400

    # Build prompt for Ollama
    type_instructions = {
        "multiple_choice": "Multiple choice: 4 options, correct_answer is index 0-3",
        "true_false": "True/False: correct_answer is boolean true or false",
        "fill_blank": "Fill blank: question has ___ for blank, correct_answer is array of accepted answers",
        "matching": 'Matching: correct_answer is object with term:definition pairs like {"Photosynthesis": "Process plants use to make food", "Respiration": "Process of breathing"}',
        "ordering": 'Ordering: correct_answer is array of items in correct sequence like ["First step", "Second step", "Third step"]',
        "image_choice": "Image choice: question asks about an image, options describe what might be shown, include image_prompt field describing what image to use",
        "image_label": "Image labeling: question asks to label parts of an image, include image_prompt and labels array",
    }

    types_text = "\n".join(
        [f"- {t}: {type_instructions.get(t, t)}" for t in question_types]
    )

    prompt = f"""You are an expert educational quiz creator. Create exactly {num_questions} high-quality quiz questions.

TOPIC: "{topic}"
{f"SUB-TOPICS/CONCEPTS: {', '.join(concepts)}" if concepts else ""}
DIFFICULTY LEVEL: {difficulty}/5 (1=easy, 5=very hard)

IMPORTANT REQUIREMENTS:
1. ALL questions MUST be directly related to "{topic}" - do not create unrelated questions
2. Questions should test understanding of the specific topic, not general knowledge
3. Make questions educational and age-appropriate
4. Ensure all facts are accurate

Question types to generate:
{types_text}

STRICT JSON FORMAT RULES:
- Return ONLY a valid JSON array, no explanations or other text
- For multiple_choice: "options" must be array of exactly 4 strings
- "correct_answer" for multiple_choice MUST be a NUMBER (0, 1, 2, or 3) representing the index
- WRONG: "correct_answer": "Paris" (text not allowed)
- CORRECT: "correct_answer": 1 (index number)

EXAMPLES for topic "{topic}":

Multiple choice example:
{{"type": "multiple_choice", "question": "A question specifically about {topic}?", "options": ["Wrong answer", "Correct answer", "Wrong answer", "Wrong answer"], "correct_answer": 1, "hints": ["Hint related to {topic}", "Another helpful hint"], "concepts": ["{topic.split()[0].lower() if topic else "general"}"], "difficulty": {difficulty}}}

True/False example:
{{"type": "true_false", "question": "A true/false statement about {topic}.", "correct_answer": true, "hints": ["Think about {topic}"], "concepts": ["{topic.split()[0].lower() if topic else "general"}"], "difficulty": {difficulty}}}

Each question object needs:
- "type": question type string
- "question": clear question text directly about {topic}
- "options": array of 4 strings (for multiple_choice only)
- "correct_answer": index 0-3 for multiple_choice, boolean for true_false
- "hints": array of 2 helpful hint strings
- "concepts": array of 1-3 topic tags
- "difficulty": number 1-5

Generate {num_questions} questions about "{topic}" now. Return ONLY valid JSON array:"""

    try:
        # Call Ollama HTTP API
        api_url = app.config.get(
            "OLLAMA_API_URL", "http://localhost:11434/api/generate"
        )
        model = app.config.get("OLLAMA_MODEL", "qwen2.5:14b")
        timeout = app.config.get("OLLAMA_TIMEOUT", 180)

        api_response = http_requests.post(
            api_url,
            json={
                "model": model,
                "prompt": prompt,
                "stream": False,
                "options": {"temperature": 0.7, "num_predict": 4096},
            },
            timeout=timeout,
        )

        if api_response.status_code != 200:
            return jsonify(
                {"error": "AI generation failed", "details": api_response.text}
            ), 500

        result = api_response.json()
        response_text = result.get("response", "").strip()

        # Clean up response - extract JSON array
        # Remove markdown code blocks if present
        response_text = re.sub(r"```json\s*", "", response_text)
        response_text = re.sub(r"```\s*", "", response_text)

        # Find JSON array
        json_match = re.search(r"\[[\s\S]*\]", response_text)
        if json_match:
            response_text = json_match.group()
        else:
            # No JSON array found - return helpful error
            logger.error(
                f"AI response did not contain JSON array: {response_text[:200]}"
            )
            return jsonify(
                {
                    "error": "AI response format error. The AI did not return valid question data.",
                    "hint": "Try a simpler topic or fewer questions.",
                    "raw": response_text[:300] if response_text else "Empty response",
                }
            ), 500

        # Fix common JSON issues
        response_text = re.sub(r",\s*]", "]", response_text)  # trailing comma
        response_text = re.sub(r",\s*}", "}", response_text)  # trailing comma in object

        # Fix malformed options arrays like [0,"text",1,"text",2,"text"]
        # Pattern: number followed by comma and string - remove the numbers
        response_text = re.sub(r'\[\s*(\d+)\s*,\s*"', '["', response_text)
        response_text = re.sub(r'",\s*(\d+)\s*,\s*"', '","', response_text)

        # Fix spaces in keys (like "fa ccan" typos from AI)
        response_text = re.sub(r'(\w+)\s+(\w+)":', r'\1\2":', response_text)

        # Parse JSON
        questions = json.loads(response_text)

        # Validate and clean questions
        valid_questions = []
        for idx, q in enumerate(questions):
            if not isinstance(q, dict):
                continue

            q_type = q.get("type", "multiple_choice")
            valid_types = [
                "multiple_choice",
                "true_false",
                "fill_blank",
                "matching",
                "ordering",
                "image_choice",
                "image_label",
            ]
            if q_type not in valid_types:
                q_type = "multiple_choice"

            # Get question text, ensure it's not empty
            question_text = (
                q.get("question", "") or q.get("text", "") or q.get("prompt", "")
            )
            if not question_text or question_text == "undefined":
                question_text = f"Question {idx + 1} about {topic}"

            # Get hints, ensure they're valid
            hints = q.get("hints", [])
            if not isinstance(hints, list):
                hints = [str(hints)] if hints else []
            hints = [str(h) for h in hints if h and str(h) != "undefined"][:2]
            if not hints:
                hints = ["Think about the topic carefully", "Review the key concepts"]

            # Get concepts
            concept_list = q.get("concepts", concepts)
            if not isinstance(concept_list, list):
                concept_list = [str(concept_list)] if concept_list else concepts
            concept_list = [
                str(c) for c in concept_list if c and str(c) != "undefined"
            ][:3]
            if not concept_list and concepts:
                concept_list = concepts[:3]
            elif not concept_list:
                concept_list = [topic.split()[0].lower()]

            cleaned = {
                "type": q_type,
                "question": question_text,
                "hints": hints,
                "concepts": concept_list,
                "difficulty": min(
                    max(int(q.get("difficulty", difficulty) or difficulty), 1), 5
                ),
            }

            # Handle image prompt for image questions
            if q_type in ["image_choice", "image_label"]:
                cleaned["image_prompt"] = q.get(
                    "image_prompt", f"An educational image related to: {question_text}"
                )
                cleaned["needs_image"] = True

            if q_type == "multiple_choice":
                options = q.get("options", [])
                if not isinstance(options, list) or len(options) < 2:
                    options = ["Option A", "Option B", "Option C", "Option D"]

                # Filter out numeric values and clean options
                # Handle malformed arrays like [0, "text", 1, "text"]
                clean_options = []
                for o in options:
                    if (
                        isinstance(o, str)
                        and o
                        and o != "undefined"
                        and not o.isdigit()
                    ):
                        clean_options.append(o)
                    elif isinstance(o, (int, float)):
                        # Skip numeric values that shouldn't be options
                        continue
                    elif o and str(o) != "undefined":
                        # Convert other types to string if meaningful
                        s = str(o)
                        if not s.isdigit() and len(s) > 1:
                            clean_options.append(s)

                # Use cleaned options or fallback
                if len(clean_options) >= 2:
                    options = clean_options
                else:
                    options = ["Option A", "Option B", "Option C", "Option D"]

                cleaned["options"] = options[:4]
                # Pad options if less than 4
                while len(cleaned["options"]) < 4:
                    cleaned["options"].append(
                        f"Option {chr(65 + len(cleaned['options']))}"
                    )

                correct = q.get("correct_answer", 0)
                try:
                    idx, found = find_option_index(correct, cleaned["options"])
                    if not found and isinstance(correct, str) and correct:
                        logger.debug(
                            f"AI Quiz: No match found for '{correct}', defaulting to 0"
                        )
                    cleaned["correct_answer"] = idx
                except (TypeError, ValueError, AttributeError) as e:
                    logger.warning(f"AI Quiz: Error parsing correct_answer: {e}")
                    cleaned["correct_answer"] = 0

            elif q_type == "image_choice":
                options = q.get("options", [])
                if not isinstance(options, list) or len(options) < 2:
                    options = ["Option A", "Option B", "Option C", "Option D"]

                # Filter out numeric values (same as multiple_choice)
                clean_options = []
                for o in options:
                    if (
                        isinstance(o, str)
                        and o
                        and o != "undefined"
                        and not o.isdigit()
                    ):
                        clean_options.append(o)
                    elif isinstance(o, (int, float)):
                        continue
                    elif o and str(o) != "undefined":
                        s = str(o)
                        if not s.isdigit() and len(s) > 1:
                            clean_options.append(s)

                if len(clean_options) >= 2:
                    options = clean_options
                else:
                    options = ["Option A", "Option B", "Option C", "Option D"]

                cleaned["options"] = options[:4]
                while len(cleaned["options"]) < 4:
                    cleaned["options"].append(
                        f"Option {chr(65 + len(cleaned['options']))}"
                    )

                # Include image_url if AI generated one
                if q.get("image_url"):
                    cleaned["image_url"] = q.get("image_url")

                correct = q.get("correct_answer", 0)
                try:
                    idx, _ = find_option_index(correct, cleaned["options"])
                    cleaned["correct_answer"] = idx
                except (TypeError, ValueError, AttributeError):
                    cleaned["correct_answer"] = 0

            elif q_type == "true_false":
                ans = q.get("correct_answer", True)
                if isinstance(ans, bool):
                    cleaned["correct_answer"] = ans
                elif isinstance(ans, str):
                    cleaned["correct_answer"] = ans.lower() in ["true", "yes", "1"]
                else:
                    cleaned["correct_answer"] = bool(ans)

            elif q_type == "fill_blank":
                ans = q.get("correct_answer", [])
                if isinstance(ans, str):
                    ans = [ans]
                elif not isinstance(ans, list):
                    ans = [str(ans)]
                cleaned["correct_answer"] = [
                    str(a) for a in ans if a and str(a) != "undefined"
                ] or ["answer"]
                # Ensure question has blank indicator
                if "___" not in cleaned["question"] and "_" not in cleaned["question"]:
                    cleaned["question"] = cleaned["question"].rstrip("?.") + " ___."

            elif q_type == "matching":
                pairs = q.get("correct_answer", q.get("pairs", {}))
                cleaned_pairs = {}

                if isinstance(pairs, dict) and pairs:
                    # Filter out undefined/empty values
                    for k, v in pairs.items():
                        k_str = str(k).strip() if k else ""
                        v_str = str(v).strip() if v else ""
                        if (
                            k_str
                            and v_str
                            and k_str.lower() != "undefined"
                            and v_str.lower() != "undefined"
                        ):
                            cleaned_pairs[k_str] = v_str

                if len(cleaned_pairs) >= 2:
                    cleaned["pairs"] = cleaned_pairs
                    cleaned["correct_answer"] = cleaned_pairs
                    logger.debug(
                        f"AI Quiz: Matching question created with {len(cleaned_pairs)} pairs"
                    )
                else:
                    # Generate topic-relevant fallback pairs
                    logger.debug(
                        f"AI Quiz: No valid pairs found, generating fallback for topic: {topic}"
                    )
                    topic_word = topic.split()[0] if topic else "Concept"
                    cleaned["pairs"] = {
                        f"{topic_word} Term A": f"Definition of {topic_word} A",
                        f"{topic_word} Term B": f"Definition of {topic_word} B",
                        f"{topic_word} Term C": f"Definition of {topic_word} C",
                    }
                    cleaned["correct_answer"] = cleaned["pairs"]

            elif q_type == "ordering":
                items = q.get("correct_answer", q.get("items", []))
                cleaned_items = []

                if isinstance(items, list):
                    for item in items:
                        item_str = str(item).strip() if item else ""
                        if item_str and item_str.lower() != "undefined":
                            cleaned_items.append(item_str)

                if len(cleaned_items) >= 2:
                    cleaned["correct_answer"] = cleaned_items
                    logger.debug(
                        f"AI Quiz: Ordering question created with {len(cleaned_items)} items"
                    )
                else:
                    # Generate topic-relevant fallback
                    logger.debug(
                        f"AI Quiz: No valid ordering items, generating fallback for topic: {topic}"
                    )
                    topic_word = topic.split()[0] if topic else "Step"
                    cleaned["correct_answer"] = [
                        f"{topic_word} - Step 1",
                        f"{topic_word} - Step 2",
                        f"{topic_word} - Step 3",
                        f"{topic_word} - Step 4",
                    ]

            elif q_type == "image_label":
                labels = q.get("labels", q.get("correct_answer", []))
                if isinstance(labels, list):
                    cleaned["labels"] = [
                        str(l) for l in labels if l and str(l) != "undefined"
                    ]
                    cleaned["correct_answer"] = cleaned["labels"]
                if not cleaned.get("labels") or len(cleaned["labels"]) < 2:
                    cleaned["labels"] = ["Label 1", "Label 2", "Label 3"]
                    cleaned["correct_answer"] = cleaned["labels"]

            valid_questions.append(cleaned)

        if not valid_questions:
            return jsonify(
                {
                    "error": "AI could not generate valid questions. Please try a different topic or simpler request."
                }
            ), 400

        # Add reference image questions if requested
        if use_reference_images:
            ref_questions = []
            # Get images from selected categories
            categories_to_use = (
                reference_categories
                if reference_categories
                else list(REFERENCE_IMAGES.keys())
            )

            for cat in categories_to_use:
                if cat in REFERENCE_IMAGES:
                    for key, img_data in REFERENCE_IMAGES[cat].items():
                        ref_questions.append(
                            create_image_question_from_reference(img_data, topic)
                        )

            # Shuffle and limit to requested count
            random.shuffle(ref_questions)
            ref_questions = ref_questions[:reference_image_count]

            # Add reference image questions to the mix
            if ref_questions:
                # Calculate how many text questions to keep
                text_questions_needed = num_questions - len(ref_questions)
                if text_questions_needed > 0:
                    valid_questions = valid_questions[:text_questions_needed]
                else:
                    valid_questions = []

                # Combine and shuffle
                valid_questions.extend(ref_questions)
                random.shuffle(valid_questions)

        return jsonify(
            {
                "success": True,
                "questions": valid_questions,
                "count": len(valid_questions),
                "reference_images_used": use_reference_images,
                "reference_image_count": len(
                    [q for q in valid_questions if q.get("is_reference_image")]
                ),
            }
        )

    except http_requests.Timeout:
        return jsonify(
            {
                "error": "AI generation timed out. Try again or reduce number of questions."
            }
        ), 500
    except http_requests.RequestException as e:
        return jsonify(
            {
                "error": f"Connection error: {str(e)}",
                "hint": "Check if Ollama server is running at the configured address.",
            }
        ), 500
    except json.JSONDecodeError as e:
        return jsonify(
            {
                "error": "Failed to parse AI response. The AI generated invalid JSON. Please try again with a simpler topic.",
                "hint": "Try reducing the number of questions or using fewer question types.",
                "raw": response_text[:500]
                if "response_text" in dir() and response_text
                else "",
            }
        ), 500
    except Exception as e:
        return jsonify(
            {
                "error": f"Generation error: {str(e)}",
                "hint": "Try again or simplify your request.",
            }
        ), 500


# ==================== PDF UPLOAD AND AI QUIZ GENERATION ====================


@app.route("/api/ai/generate-quiz-from-pdf", methods=["POST"])
@login_required
@teacher_required
@csrf.exempt
def generate_quiz_from_pdf():
    """Generate quiz questions from uploaded PDF using AI."""
    import requests as http_requests
    import re
    from utils.pdf_processor import PDFProcessor, generate_quiz_from_pdf_prompt

    if "pdf_file" not in request.files:
        return jsonify({"error": "No PDF file uploaded"}), 400

    pdf_file = request.files["pdf_file"]
    if pdf_file.filename == "":
        return jsonify({"error": "No file selected"}), 400

    if not pdf_file.filename.lower().endswith(".pdf"):
        return jsonify({"error": "File must be a PDF"}), 400

    # Get parameters
    user_prompt = request.form.get(
        "prompt", "Create a comprehensive quiz covering the main topics"
    )
    quiz_type = request.form.get("quiz_type", "multiple_choice")
    num_questions = min(int(request.form.get("num_questions", 10)), 20)
    difficulty = int(request.form.get("difficulty", 3))

    try:
        # Extract text from PDF
        pdf_text = PDFProcessor.extract_text_from_pdf(pdf_file)

        if len(pdf_text) < 100:
            return jsonify(
                {"error": "PDF contains too little text to generate questions"}
            ), 400

        # Build AI prompt
        prompt = f"""You are an expert educational quiz creator.

=== MOST IMPORTANT INSTRUCTION ===
THE TEACHER HAS SPECIFICALLY REQUESTED: "{user_prompt}"

You MUST follow this instruction EXACTLY. If the teacher says "Chapter 3" or "only Chapter 3", you must ONLY create questions from Chapter 3 content. IGNORE all other chapters completely.

=== STRICT RULES ===
1. ONLY create questions from the specific section/chapter the teacher requested
2. If teacher says "Chapter 3", DO NOT include ANY content from Chapter 1 or Chapter 2
3. Read the teacher's instruction carefully - they may specify a chapter, topic, or section
4. ONLY use information explicitly stated in the requested section
5. DO NOT add external knowledge or make up facts
6. All answers must be verifiable from the specified section only

=== CONTENT FROM UPLOADED FILE ===
{pdf_text[:20000]}
=== END OF CONTENT ===

Based on the teacher's instruction ("{user_prompt}"), create EXACTLY {num_questions} {quiz_type.replace("_", " ")} questions at difficulty level {difficulty}/5.

REMEMBER: Only use content from the section the teacher specified. If they said "Chapter 3", use ONLY Chapter 3 content.

Return ONLY a valid JSON array with this format:
[
  {{
    "type": "{quiz_type}",
    "question": "Question based on the content",
    "options": ["Option A", "Option B", "Option C", "Option D"],
    "correct_answer": 0,
    "hints": ["Hint from the content", "Another helpful hint"],
    "concepts": ["concept1", "concept2"],
    "difficulty": {difficulty}
  }}
]

For fill_blank questions:
- Use "___" for the blank in the question
- correct_answer should be an array of accepted answers

For true_false questions:
- correct_answer should be true or false (boolean)

Return ONLY valid JSON array:"""

        # Call Ollama API
        api_url = app.config.get(
            "OLLAMA_API_URL", "http://localhost:11434/api/generate"
        )
        model = app.config.get("OLLAMA_MODEL", "qwen2.5:14b")
        timeout = app.config.get("OLLAMA_TIMEOUT", 300)

        api_response = http_requests.post(
            api_url,
            json={
                "model": model,
                "prompt": prompt,
                "stream": False,
                "options": {"temperature": 0.5, "num_predict": 8192},
            },
            timeout=timeout,
        )

        if api_response.status_code != 200:
            return jsonify(
                {"error": "AI generation failed", "details": api_response.text}
            ), 500

        result = api_response.json()
        response_text = result.get("response", "").strip()

        # Clean up response
        response_text = re.sub(r"```json\s*", "", response_text)
        response_text = re.sub(r"```\s*", "", response_text)

        # Find JSON array
        json_match = re.search(r"\[[\s\S]*\]", response_text)
        if json_match:
            response_text = json_match.group()

        # Fix common JSON issues
        response_text = re.sub(r",\s*]", "]", response_text)
        response_text = re.sub(r",\s*}", "}", response_text)

        questions = json.loads(response_text)

        # Validate questions
        valid_questions = []
        for q in questions:
            if isinstance(q, dict) and q.get("question"):
                # Ensure hints are valid
                hints = q.get("hints", [])
                if not isinstance(hints, list):
                    hints = [str(hints)] if hints else []
                hints = [str(h) for h in hints if h][:2]
                if not hints:
                    hints = ["Review the content carefully", "Look for key terms"]

                q["hints"] = hints

                # Clean fill_blank answers - remove extra spaces
                if q.get("type") == "fill_blank":
                    correct = q.get("correct_answer", [])
                    if isinstance(correct, list):
                        q["correct_answer"] = [str(a).strip() for a in correct]
                    elif isinstance(correct, str):
                        q["correct_answer"] = [correct.strip()]

                valid_questions.append(q)

        if not valid_questions:
            return jsonify(
                {"error": "AI could not generate valid questions from this PDF"}
            ), 400

        return jsonify(
            {
                "success": True,
                "questions": valid_questions,
                "count": len(valid_questions),
                "source": "pdf_upload",
            }
        )

    except ValueError as e:
        return jsonify({"error": str(e)}), 400
    except json.JSONDecodeError:
        return jsonify(
            {
                "error": "AI generated invalid response. Try with a clearer PDF or simpler request."
            }
        ), 500
    except Exception as e:
        logger.error(f"PDF quiz generation error: {e}")
        return jsonify({"error": f"Error processing PDF: {str(e)}"}), 500


# ==================== REPORT DOWNLOAD ROUTES ====================


@app.route("/api/reports/student/<int:student_id>/xlsx")
@login_required
@teacher_required
def download_student_report_xlsx(student_id):
    """Download student report as Excel file."""
    from utils.pdf_processor import ReportGenerator

    student = User.query.get_or_404(student_id)

    # Verify teacher has access to this student
    teacher_class_ids = [c.id for c in current_user.taught_classes]
    student_class_ids = [e.class_id for e in student.enrollments]
    if not any(cid in teacher_class_ids for cid in student_class_ids):
        return jsonify({"error": "Access denied"}), 403

    # Gather data
    student_data = {
        "name": student.name,
        "email": student.email,
        "student_id": student.student_id,
    }

    attempts = []
    for attempt in student.quiz_attempts.order_by(QuizAttempt.started_at.desc()).all():
        attempts.append(
            {
                "quiz_title": attempt.quiz.title,
                "score": attempt.score or 0,
                "max_score": attempt.max_score or 0,
                "status": attempt.status,
                "date": attempt.started_at.strftime("%Y-%m-%d %H:%M")
                if attempt.started_at
                else "N/A",
            }
        )

    mastery_data = []
    for m in ConceptMastery.query.filter_by(student_id=student_id).all():
        mastery_data.append(
            {
                "concept": m.concept_tag,
                "score": m.mastery_score,
                "correct": m.correct_count,
                "total": m.total_count,
                "updated": m.last_updated.strftime("%Y-%m-%d")
                if m.last_updated
                else "N/A",
            }
        )

    # Generate report
    output = ReportGenerator.generate_student_report_xlsx(
        student_data, attempts, mastery_data
    )

    from flask import send_file

    return send_file(
        output,
        mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        as_attachment=True,
        download_name=f"student_report_{student.name.replace(' ', '_')}_{datetime.now().strftime('%Y%m%d')}.xlsx",
    )


@app.route("/api/reports/student/<int:student_id>/pdf")
@login_required
@teacher_required
def download_student_report_pdf(student_id):
    """Download student report as PDF file (portrait, page 1: summary, page 2+: timeline)."""
    from flask import send_file
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import letter
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.lib.units import inch
    from reportlab.platypus import (
        SimpleDocTemplate,
        Table,
        TableStyle,
        Paragraph,
        Spacer,
        PageBreak,
    )
    import io

    student = User.query.get_or_404(student_id)

    # Verify teacher has access to this student
    teacher_class_ids = [c.id for c in current_user.taught_classes]
    student_class_ids = [e.class_id for e in student.enrollments]
    if not any(cid in teacher_class_ids for cid in student_class_ids):
        return jsonify({"error": "Access denied"}), 403

    # Gather data
    attempts = student.quiz_attempts.order_by(QuizAttempt.started_at.desc()).all()
    mastery_records = ConceptMastery.query.filter_by(student_id=student_id).all()
    behavior_events = (
        BehaviorEvent.query.join(QuizAttempt)
        .filter(QuizAttempt.student_id == student_id)
        .order_by(BehaviorEvent.timestamp.desc())
        .all()
    )

    # Calculate stats
    completed_attempts = [a for a in attempts if a.status == "completed"]
    avg_score = 0
    if completed_attempts:
        scores = [
            (a.score / a.max_score * 100) for a in completed_attempts if a.max_score
        ]
        avg_score = round(sum(scores) / len(scores), 1) if scores else 0

    hints_used = len([e for e in behavior_events if e.event_type == "hint_requested"])
    focus_lost = len([e for e in behavior_events if e.event_type == "focus_lost"])

    # Create PDF
    output = io.BytesIO()
    doc = SimpleDocTemplate(
        output,
        pagesize=letter,  # Portrait
        leftMargin=0.75 * inch,
        rightMargin=0.75 * inch,
        topMargin=0.75 * inch,
        bottomMargin=0.75 * inch,
    )

    elements = []
    styles = getSampleStyleSheet()

    # Custom styles
    title_style = ParagraphStyle(
        "CustomTitle",
        parent=styles["Heading1"],
        fontSize=20,
        spaceAfter=6,
        textColor=colors.HexColor("#4F46E5"),
    )
    heading_style = ParagraphStyle(
        "CustomHeading",
        parent=styles["Heading2"],
        fontSize=14,
        spaceBefore=15,
        spaceAfter=8,
        textColor=colors.HexColor("#1F2937"),
    )
    normal_style = styles["Normal"]

    # ==================== PAGE 1: SUMMARY ====================
    elements.append(Paragraph("Student Learning Report", title_style))
    elements.append(
        Paragraph(
            f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M')}", normal_style
        )
    )
    elements.append(Spacer(1, 20))

    # Student Info
    elements.append(Paragraph("Student Information", heading_style))
    info_data = [
        ["Name:", student.name],
        ["Email:", student.email],
        ["Student ID:", student.student_id or "N/A"],
    ]
    info_table = Table(info_data, colWidths=[1.5 * inch, 4 * inch])
    info_table.setStyle(
        TableStyle(
            [
                ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 10),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ]
        )
    )
    elements.append(info_table)
    elements.append(Spacer(1, 15))

    # Key Statistics
    elements.append(Paragraph("Performance Summary", heading_style))
    stats_data = [
        ["Metric", "Value"],
        ["Total Quiz Attempts", str(len(attempts))],
        ["Completed Quizzes", str(len(completed_attempts))],
        ["Average Score", f"{avg_score}%"],
        ["Hints Used", str(hints_used)],
        ["Focus Lost Events", str(focus_lost)],
    ]
    stats_table = Table(stats_data, colWidths=[3 * inch, 2 * inch])
    stats_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#4F46E5")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 10),
                ("ALIGN", (1, 0), (1, -1), "CENTER"),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#E5E7EB")),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
                ("TOPPADDING", (0, 0), (-1, -1), 8),
            ]
        )
    )
    elements.append(stats_table)
    elements.append(Spacer(1, 15))

    # Concept Mastery
    if mastery_records:
        elements.append(Paragraph("Concept Mastery", heading_style))
        mastery_data = [["Concept", "Correct", "Total", "Mastery %"]]
        for m in sorted(mastery_records, key=lambda x: x.mastery_score, reverse=True):
            mastery_data.append(
                [
                    m.concept_tag,
                    str(m.correct_count),
                    str(m.total_count),
                    f"{round(m.mastery_score * 100)}%",
                ]
            )
        mastery_table = Table(
            mastery_data, colWidths=[2.5 * inch, 1 * inch, 1 * inch, 1 * inch]
        )
        mastery_table.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#4F46E5")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                    ("FONTSIZE", (0, 0), (-1, -1), 9),
                    ("ALIGN", (1, 0), (-1, -1), "CENTER"),
                    ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#E5E7EB")),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
                    ("TOPPADDING", (0, 0), (-1, -1), 6),
                ]
            )
        )
        elements.append(mastery_table)
        elements.append(Spacer(1, 15))

    # Recent Attempts (top 10)
    if attempts:
        elements.append(Paragraph("Recent Quiz Attempts", heading_style))
        attempts_data = [["Quiz", "Score", "Status", "Date"]]
        for a in attempts[:10]:
            score_str = f"{a.score}/{a.max_score}" if a.score is not None else "-"
            date_str = a.started_at.strftime("%Y-%m-%d") if a.started_at else "N/A"
            attempts_data.append([a.quiz.title[:30], score_str, a.status, date_str])
        attempts_table = Table(
            attempts_data, colWidths=[2.5 * inch, 1 * inch, 1 * inch, 1 * inch]
        )
        attempts_table.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#4F46E5")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                    ("FONTSIZE", (0, 0), (-1, -1), 9),
                    ("ALIGN", (1, 0), (-1, -1), "CENTER"),
                    ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#E5E7EB")),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
                    ("TOPPADDING", (0, 0), (-1, -1), 6),
                ]
            )
        )
        elements.append(attempts_table)

    # ==================== PAGE 2+: BEHAVIOR TIMELINE ====================
    if behavior_events:
        elements.append(PageBreak())
        elements.append(Paragraph("Learning Behavior Timeline", title_style))
        elements.append(
            Paragraph(f"Total Events: {len(behavior_events)}", normal_style)
        )
        elements.append(Spacer(1, 15))

        timeline_data = [["Time", "Event Type", "Details"]]
        for event in behavior_events[:100]:  # Limit to 100 events
            data = event.get_event_data()
            time_str = (
                event.timestamp.strftime("%m/%d %H:%M:%S") if event.timestamp else "N/A"
            )

            # Format event type
            event_type = event.event_type.replace("_", " ").title()

            # Format details based on event type
            if event.event_type == "hint_requested":
                details = f"Hint #{data.get('hint_number', data.get('hint_level', 1))}"
            elif event.event_type == "answer_changed":
                details = f"Option {data.get('from', '?')} → {data.get('to', '?')}"
            elif event.event_type == "question_started":
                details = f"Question #{data.get('question_index', 0) + 1}"
            elif event.event_type == "step_completed":
                correct = "Correct" if data.get("correct") else "Incorrect"
                details = f"Step {data.get('step_index', 0) + 1} ({correct})"
            elif event.event_type == "pause_detected":
                details = f"Paused {data.get('duration_seconds', 0):.0f}s"
            elif event.event_type == "focus_lost":
                details = "Left quiz page"
            elif event.event_type == "focus_gained":
                details = "Returned to quiz"
            else:
                details = str(data)[:50] if data else "-"

            timeline_data.append([time_str, event_type, details])

        timeline_table = Table(
            timeline_data, colWidths=[1.3 * inch, 1.5 * inch, 3.5 * inch]
        )
        timeline_table.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#4F46E5")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                    ("FONTSIZE", (0, 0), (-1, -1), 8),
                    ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#E5E7EB")),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
                    ("TOPPADDING", (0, 0), (-1, -1), 4),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    (
                        "ROWBACKGROUNDS",
                        (0, 1),
                        (-1, -1),
                        [colors.white, colors.HexColor("#F9FAFB")],
                    ),
                ]
            )
        )
        elements.append(timeline_table)

    # Build PDF
    doc.build(elements)
    output.seek(0)

    return send_file(
        output,
        mimetype="application/pdf",
        as_attachment=True,
        download_name=f"student_report_{student.name.replace(' ', '_')}_{datetime.now().strftime('%Y%m%d')}.pdf",
    )


@app.route("/api/reports/class/<int:class_id>/xlsx")
@login_required
@teacher_required
def download_class_report_xlsx(class_id):
    """Download class report as Excel file."""
    from utils.pdf_processor import ReportGenerator

    class_obj = Class.query.get_or_404(class_id)
    if class_obj.teacher_id != current_user.id:
        return jsonify({"error": "Access denied"}), 403

    class_data = {"name": class_obj.name, "teacher": current_user.name}

    students = []
    for enrollment in class_obj.enrollments:
        student = enrollment.student
        completed = (
            QuizAttempt.query.filter_by(student_id=student.id, status="completed")
            .join(Quiz)
            .filter(Quiz.class_id == class_id)
            .count()
        )

        attempts = (
            QuizAttempt.query.filter_by(student_id=student.id, status="completed")
            .join(Quiz)
            .filter(Quiz.class_id == class_id)
            .all()
        )

        avg_score = 0
        if attempts:
            scores = [(a.score / a.max_score * 100) for a in attempts if a.max_score]
            avg_score = round(sum(scores) / len(scores), 1) if scores else 0

        hints = (
            BehaviorEvent.query.join(QuizAttempt)
            .filter(
                QuizAttempt.student_id == student.id,
                BehaviorEvent.event_type == "hint_requested",
            )
            .count()
        )

        students.append(
            {
                "name": student.name,
                "email": student.email,
                "completed": completed,
                "avg_score": avg_score,
                "hints_used": hints,
            }
        )

    output = ReportGenerator.generate_class_report_xlsx(class_data, students, [])

    from flask import send_file

    return send_file(
        output,
        mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        as_attachment=True,
        download_name=f"class_report_{class_obj.name.replace(' ', '_')}_{datetime.now().strftime('%Y%m%d')}.xlsx",
    )


@app.route("/api/reports/scores/pdf", methods=["POST"])
@login_required
@teacher_required
@csrf.exempt
def download_scores_pdf():
    """Download score report as PDF."""
    from utils.pdf_processor import ReportGenerator

    data = request.get_json()
    title = data.get("title", "Score Report")
    rows = data.get("data", [])
    columns = data.get(
        "columns", ["Name", "Score", "Max Score", "Percentage", "Status"]
    )

    output = ReportGenerator.generate_score_report_pdf(title, rows, columns)

    from flask import send_file

    return send_file(
        output,
        mimetype="application/pdf",
        as_attachment=True,
        download_name=f"score_report_{datetime.now().strftime('%Y%m%d_%H%M')}.pdf",
    )


# ==================== AI HINTS ROUTE ====================


@app.route("/api/ai/generate-hint", methods=["POST"])
@login_required
@csrf.exempt
def generate_ai_hint():
    """Generate contextual hint for a question using AI."""
    import requests as http_requests

    data = request.get_json()
    question_text = data.get("question", "")
    question_type = data.get("question_type", "multiple_choice")
    options = data.get("options", [])
    existing_hints = data.get("existing_hints", [])

    if not question_text:
        return jsonify({"error": "Question text required"}), 400

    prompt = f"""You are a helpful tutor. A student needs a hint for this question.

Question: {question_text}
Question Type: {question_type}
{f"Options: {', '.join(options)}" if options else ""}

Previous hints given: {", ".join(existing_hints) if existing_hints else "None"}

Provide ONE helpful hint that:
1. Guides the student toward the answer without giving it away
2. Is different from any previous hints
3. Encourages critical thinking
4. Is concise (1-2 sentences)

Return ONLY the hint text, nothing else:"""

    try:
        api_url = app.config.get(
            "OLLAMA_API_URL", "http://localhost:11434/api/generate"
        )
        model = app.config.get("OLLAMA_MODEL", "qwen2.5:14b")

        api_response = http_requests.post(
            api_url,
            json={
                "model": model,
                "prompt": prompt,
                "stream": False,
                "options": {"temperature": 0.7, "num_predict": 200},
            },
            timeout=30,
        )

        if api_response.status_code == 200:
            result = api_response.json()
            hint = result.get("response", "").strip()
            # Clean up hint
            hint = hint.replace("Hint:", "").replace("hint:", "").strip()
            if hint:
                return jsonify({"success": True, "hint": hint})

        return jsonify({"error": "Could not generate hint"}), 500

    except Exception as e:
        logger.error(f"AI hint generation error: {e}")
        return jsonify({"error": "Hint generation failed"}), 500


# ==================== STUDENT MANAGEMENT ====================


@app.route("/api/class/<int:class_id>/available-students")
@login_required
@teacher_required
def get_available_students(class_id):
    """Get list of students from Notion not enrolled in a class."""
    from utils.notion_client import NotionClient

    class_obj = Class.query.get_or_404(class_id)
    if class_obj.teacher_id != current_user.id:
        return jsonify({"error": "Access denied"}), 403

    # Get notion_ids of already enrolled students
    enrolled_notion_ids = set()
    for e in class_obj.enrollments:
        if e.student and e.student.notion_id:
            enrolled_notion_ids.add(e.student.notion_id)

    # Fetch students from Notion
    notion = NotionClient()
    notion_students = notion.get_students()

    # Filter out already enrolled students
    available = []
    for s in notion_students:
        if s["notion_id"] not in enrolled_notion_ids:
            available.append({"notion_id": s["notion_id"], "name": s["name"]})

    return jsonify({"students": available})


@app.route("/api/class/<int:class_id>/add-student", methods=["POST"])
@login_required
@teacher_required
@csrf.exempt
def api_add_student_to_class(class_id):
    """Add a student to a class (teacher manual enrollment via API)."""
    from utils.notion_client import NotionClient

    class_obj = Class.query.get_or_404(class_id)
    if class_obj.teacher_id != current_user.id:
        return jsonify({"error": "Access denied"}), 403

    data = request.get_json()
    notion_id = data.get("notion_id")
    student_name = data.get("name")

    if not notion_id:
        return jsonify({"error": "Student selection required"}), 400

    # Find or create student by notion_id
    student = User.query.filter_by(notion_id=notion_id).first()

    if not student:
        # Create new student from Notion data
        placeholder_email = f"{notion_id.replace('-', '')}@notion.local"
        student = User(
            notion_id=notion_id,
            email=placeholder_email,
            name=student_name or "Student",
            role="student",
            student_id=User.generate_student_id(),
        )
        db.session.add(student)
        db.session.commit()

    # Check if already enrolled
    existing = ClassEnrollment.query.filter_by(
        class_id=class_id, student_id=student.id
    ).first()
    if existing:
        return jsonify({"error": "Student already enrolled"}), 400

    enrollment = ClassEnrollment(class_id=class_id, student_id=student.id)
    db.session.add(enrollment)
    db.session.commit()

    return jsonify({"success": True, "message": f"{student.name} added to class"})


# ==================== CLASS ANALYTICS API ====================


@app.route("/api/class/<int:class_id>/analytics")
@login_required
@teacher_required
def get_class_analytics(class_id):
    """Get comprehensive learning behavior analytics for a class."""
    from utils.behavior_tracker import BehaviorTracker

    # Verify teacher owns this class
    class_obj = Class.query.get_or_404(class_id)
    if class_obj.teacher_id != current_user.id:
        return jsonify({"error": "Access denied"}), 403

    analytics = BehaviorTracker.get_class_analytics(class_id)
    return jsonify(analytics)


@app.route("/api/class/<int:class_id>/analytics/ai")
@login_required
@teacher_required
def get_class_ai_insights(class_id):
    """Get AI-powered insights for class learning behavior."""
    from utils.behavior_tracker import BehaviorTracker

    # Verify teacher owns this class
    class_obj = Class.query.get_or_404(class_id)
    if class_obj.teacher_id != current_user.id:
        return jsonify({"error": "Access denied"}), 403

    insights = BehaviorTracker.generate_ai_insights(class_id)
    return jsonify(insights)


@app.route("/api/class/<int:class_id>/export")
@login_required
@teacher_required
def export_class_data(class_id):
    """Export class learning behavior data in JSON or CSV format."""
    from utils.behavior_tracker import BehaviorTracker
    from flask import Response

    # Verify teacher owns this class
    class_obj = Class.query.get_or_404(class_id)
    if class_obj.teacher_id != current_user.id:
        return jsonify({"error": "Access denied"}), 403

    format_type = request.args.get("format", "json")

    if format_type == "csv":
        data = BehaviorTracker.export_class_data(class_id, "csv")
        return Response(
            data,
            mimetype="text/csv",
            headers={
                "Content-Disposition": f"attachment; filename=class_{class_id}_analytics.csv"
            },
        )
    else:
        data = BehaviorTracker.export_class_data(class_id, "json")
        return Response(
            data,
            mimetype="application/json",
            headers={
                "Content-Disposition": f"attachment; filename=class_{class_id}_analytics.json"
            },
        )


@app.route("/api/student/<int:student_id>/analytics")
@login_required
@teacher_required
def get_student_analytics(student_id):
    """Get comprehensive learning behavior profile for a student."""
    from utils.behavior_tracker import BehaviorTracker

    # Verify the student is in one of the teacher's classes
    student = User.query.get_or_404(student_id)
    if not student.is_student():
        return jsonify({"error": "User is not a student"}), 400

    # Check if student is in any of teacher's classes
    teacher_classes = current_user.taught_classes.all()
    student_in_class = any(student in c.students.all() for c in teacher_classes)

    if not student_in_class:
        return jsonify({"error": "Access denied"}), 403

    profile = BehaviorTracker.get_student_profile(student_id)
    return jsonify(profile)


@app.route("/api/student/<int:student_id>/export")
@login_required
@teacher_required
def export_student_data(student_id):
    """Export student learning behavior data."""
    from utils.behavior_tracker import BehaviorTracker
    from flask import Response

    # Verify the student is in one of the teacher's classes
    student = User.query.get_or_404(student_id)
    if not student.is_student():
        return jsonify({"error": "User is not a student"}), 400

    # Check if student is in any of teacher's classes
    teacher_classes = current_user.taught_classes.all()
    student_in_class = any(student in c.students.all() for c in teacher_classes)

    if not student_in_class:
        return jsonify({"error": "Access denied"}), 403

    format_type = request.args.get("format", "json")
    data = BehaviorTracker.export_student_data(student_id, format_type)

    if format_type == "csv":
        return Response(
            data,
            mimetype="text/csv",
            headers={
                "Content-Disposition": f"attachment; filename=student_{student_id}_analytics.csv"
            },
        )
    else:
        return Response(
            data,
            mimetype="application/json",
            headers={
                "Content-Disposition": f"attachment; filename=student_{student_id}_analytics.json"
            },
        )


@app.route("/teacher/class/<int:class_id>/analytics")
@login_required
@teacher_required
def class_analytics_page(class_id):
    """Display class analytics dashboard."""
    from utils.behavior_tracker import BehaviorTracker

    class_obj = Class.query.get_or_404(class_id)
    if class_obj.teacher_id != current_user.id:
        flash("Access denied.", "error")
        return redirect(url_for("teacher_dashboard"))

    analytics = BehaviorTracker.get_class_analytics(class_id)

    return render_template(
        "teacher/class-analytics.html", class_obj=class_obj, analytics=analytics
    )


# ==================== CLASSROOM BEHAVIOR INTEGRATION ====================
# ICAN Eduspace Ontology Phase 1: Bridge between monitoring app and quiz platform

_classroom_integration = None

def get_classroom_integration():
    global _classroom_integration
    if _classroom_integration is None:
        import models as models_module
        from utils.classroom_integration import ClassroomIntegration
        _classroom_integration = ClassroomIntegration(db, models_module, app.config)
    return _classroom_integration


@app.route("/api/classroom/resolve-student", methods=["GET"])
@csrf.exempt
def classroom_resolve_student():
    """Resolve a student name to a platform user ID.
    Used by the monitoring app to match detected persons to quiz platform students."""
    name = request.args.get("name", "").strip()
    if not name:
        return jsonify({"found": False, "error": "Name parameter required"}), 400

    integration = get_classroom_integration()
    student = integration.resolve_student(name)

    if student:
        return jsonify({"found": True, "student": student})
    return jsonify({"found": False})


@app.route("/api/classroom/receive-behavior", methods=["POST"])
@csrf.exempt
def classroom_receive_behavior():
    """Receive behavioral session data from the monitoring system.
    Maps to ICAN Ontology Sources 1, 3, 4, 6."""
    if not app.config.get("ENABLE_CLASSROOM_INTEGRATION", True):
        return jsonify({"error": "Classroom integration is disabled"}), 403

    data = request.get_json()
    if not data:
        return jsonify({"error": "JSON body required"}), 400

    required_fields = ["monitoring_session_id"]
    missing = [f for f in required_fields if f not in data]
    if missing:
        return jsonify({"error": f"Missing required fields: {missing}"}), 400

    integration = get_classroom_integration()
    result = integration.store_behavior_session(data)

    return jsonify(result)


@app.route("/api/classroom/student/<int:student_id>/behavior-summary", methods=["GET"])
@login_required
def classroom_behavior_summary(student_id):
    """Get classroom behavior summary for a student.
    Maps to ICAN Ontology Sources 1 and 4."""
    student = User.query.get_or_404(student_id)

    # Access control: teacher of student's class or the student themselves
    if current_user.is_teacher():
        teacher_classes = current_user.taught_classes.all()
        student_in_class = any(student in c.students.all() for c in teacher_classes)
        if not student_in_class:
            return jsonify({"error": "Access denied"}), 403
    elif current_user.id != student_id:
        return jsonify({"error": "Access denied"}), 403

    integration = get_classroom_integration()
    summary = integration.get_behavior_summary(student_id)
    return jsonify(summary)


@app.route("/api/classroom/correlation/<int:student_id>", methods=["GET"])
@login_required
@teacher_required
def classroom_correlation(student_id):
    """Correlate classroom behavior with quiz performance.
    ICAN Ontology cross-source analysis (Sources 1+2+4)."""
    student = User.query.get_or_404(student_id)

    teacher_classes = current_user.taught_classes.all()
    student_in_class = any(student in c.students.all() for c in teacher_classes)
    if not student_in_class:
        return jsonify({"error": "Access denied"}), 403

    integration = get_classroom_integration()
    correlation = integration.get_student_correlation(student_id)
    return jsonify(correlation)


@app.route("/api/classroom/ontology-profile/<int:student_id>", methods=["GET"])
@login_required
@teacher_required
def classroom_ontology_profile(student_id):
    """Get full ICAN Eduspace Ontology profile for a student.
    Combines all 8 data sources."""
    student = User.query.get_or_404(student_id)

    teacher_classes = current_user.taught_classes.all()
    student_in_class = any(student in c.students.all() for c in teacher_classes)
    if not student_in_class:
        return jsonify({"error": "Access denied"}), 403

    integration = get_classroom_integration()
    profile = integration.compute_ontology_profile(student_id)
    return jsonify(profile)


@app.route("/api/classroom/receive-report", methods=["POST"])
@csrf.exempt
def classroom_receive_report():
    """Receive a monitoring session report and analyze it with AI.

    Expects JSON with:
        - monitoring_session_id: str
        - session_date: str (ISO format)
        - subject: str
        - report_text: str (full monitoring report)
        - student_count: int

    Returns AI analysis of the classroom behavior report.
    """
    data = request.get_json()
    if not data:
        return jsonify({"error": "No JSON data provided"}), 400

    report_text = data.get("report_text")
    if not report_text:
        return jsonify({"error": "Missing report_text"}), 400

    monitoring_session_id = data.get("monitoring_session_id")
    if not monitoring_session_id:
        return jsonify({"error": "Missing monitoring_session_id"}), 400

    integration = get_classroom_integration()

    # Run AI analysis on the report
    analysis_result = integration.analyze_behavior_report(
        report_text=report_text,
        session_data=data,
    )

    if not analysis_result.get("success"):
        return jsonify({
            "error": "AI analysis failed",
            "details": analysis_result.get("error"),
        }), 500

    # Store the analysis in any existing behavior session records
    store_result = integration.store_report_analysis(
        monitoring_session_id=monitoring_session_id,
        analysis=analysis_result["analysis"],
        report_text=report_text,
        student_count=data.get("student_count", 0),
    )

    return jsonify({
        "success": True,
        "analysis": analysis_result["analysis"],
        "model": analysis_result.get("model"),
        "analyzed_at": analysis_result.get("analyzed_at"),
        "stored": store_result,
    })


# ==================== INITIALIZATION ====================


def create_tables():
    with app.app_context():
        db.create_all()


if __name__ == "__main__":
    import os

    create_tables()
    # Use environment variable for debug mode, default to False in production
    debug_mode = os.environ.get("FLASK_DEBUG", "false").lower() == "true"
    port = int(os.environ.get("PORT", 5002))
    app.run(debug=debug_mode, port=port, host="0.0.0.0")
