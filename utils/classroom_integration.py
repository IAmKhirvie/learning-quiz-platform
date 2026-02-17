"""
Classroom Integration Module
Receives and processes behavioral data from the Classroom Monitoring system.
Provides correlation analysis between classroom behavior and quiz performance.
Maps to ICAN Eduspace Ontology data sources.
"""

import logging
import requests as http_requests
from datetime import datetime, timedelta
from typing import Dict, Optional, List

logger = logging.getLogger(__name__)


class ClassroomIntegration:
    """Handles integration with the Classroom Behavior Detection system."""

    def __init__(self, db, models, app_config=None):
        self.db = db
        self.models = models
        self.app_config = app_config or {}

    def resolve_student(self, name: str) -> Optional[Dict]:
        """Resolve a student name to a platform user.

        Uses normalized name matching (case-insensitive, trimmed).
        Maps to Ontology Source 7: Student Metadata.
        """
        if not name or name == "__health_check__":
            return None

        normalized = name.strip().lower()

        # Try exact match first (case-insensitive)
        student = self.models.User.query.filter(
            self.models.User.role == 'student',
            self.models.User.deleted_at.is_(None),
            self.db.func.lower(self.models.User.name) == normalized
        ).first()

        if student:
            return {
                "id": student.id,
                "name": student.name,
                "student_id": student.student_id,
                "notion_id": student.notion_id,
            }

        # Try partial match (name contains search term)
        students = self.models.User.query.filter(
            self.models.User.role == 'student',
            self.models.User.deleted_at.is_(None),
            self.db.func.lower(self.models.User.name).contains(normalized)
        ).all()

        if len(students) == 1:
            s = students[0]
            return {
                "id": s.id,
                "name": s.name,
                "student_id": s.student_id,
                "notion_id": s.notion_id,
            }

        return None

    def store_behavior_session(self, data: Dict) -> Dict:
        """Store incoming behavioral session data.

        Args:
            data: Dict with keys: monitoring_session_id, session_date, subject,
                  person_name, behavior_counts, behavior_durations,
                  engagement_score, attention_score, participation_count,
                  distraction_count, ai_analysis

        Returns:
            Dict with success status and session record info.
        """
        # Resolve student
        person_name = data.get("person_name", "")
        student = self.resolve_student(person_name)
        student_id = student["id"] if student else None

        # Parse session date
        session_date_str = data.get("session_date")
        session_date = datetime.utcnow()
        if session_date_str:
            try:
                session_date = datetime.fromisoformat(session_date_str.replace('Z', '+00:00'))
            except (ValueError, AttributeError):
                pass

        # Check for duplicate (same monitoring session + same person)
        # Use student_id if matched, otherwise use person_name
        if student_id:
            existing = self.models.ClassroomBehaviorSession.query.filter_by(
                monitoring_session_id=data.get("monitoring_session_id"),
                student_id=student_id
            ).first()
        else:
            existing = self.models.ClassroomBehaviorSession.query.filter_by(
                monitoring_session_id=data.get("monitoring_session_id"),
                person_name=person_name
            ).first()

        if existing:
            # Update existing record
            existing.set_behavior_counts(data.get("behavior_counts", {}))
            existing.set_behavior_durations(data.get("behavior_durations", {}))
            existing.engagement_score = data.get("engagement_score")
            existing.attention_score = data.get("attention_score")
            existing.participation_count = data.get("participation_count", 0)
            existing.distraction_count = data.get("distraction_count", 0)
            existing.ai_analysis = data.get("ai_analysis")
            self.db.session.commit()

            return {
                "success": True,
                "action": "updated",
                "session_id": existing.id,
                "student_matched": student is not None,
                "student_name": student["name"] if student else person_name,
            }

        # Create new record
        session = self.models.ClassroomBehaviorSession(
            student_id=student_id,
            person_name=person_name,
            monitoring_session_id=data.get("monitoring_session_id"),
            session_date=session_date,
            subject=data.get("subject"),
            engagement_score=data.get("engagement_score"),
            attention_score=data.get("attention_score"),
            participation_count=data.get("participation_count", 0),
            distraction_count=data.get("distraction_count", 0),
            ai_analysis=data.get("ai_analysis"),
        )
        session.set_behavior_counts(data.get("behavior_counts", {}))
        session.set_behavior_durations(data.get("behavior_durations", {}))

        self.db.session.add(session)
        self.db.session.commit()

        return {
            "success": True,
            "action": "created",
            "session_id": session.id,
            "student_matched": student is not None,
            "student_name": student["name"] if student else person_name,
        }

    def get_behavior_summary(self, student_id: int) -> Dict:
        """Get aggregated classroom behavior summary for a student.

        Maps to ICAN Ontology Sources 1 (Learning Behavior) and 4 (Emotional/Behavioral).
        """
        sessions = self.models.ClassroomBehaviorSession.query.filter_by(
            student_id=student_id
        ).order_by(
            self.models.ClassroomBehaviorSession.session_date.desc()
        ).all()

        if not sessions:
            return {
                "student_id": student_id,
                "total_sessions": 0,
                "avg_engagement": None,
                "avg_attention": None,
                "sessions": [],
            }

        total_engagement = 0
        total_attention = 0
        total_participation = 0
        total_distraction = 0
        aggregated_counts = {}
        aggregated_durations = {}

        session_list = []
        for s in sessions:
            total_engagement += (s.engagement_score or 0)
            total_attention += (s.attention_score or 0)
            total_participation += (s.participation_count or 0)
            total_distraction += (s.distraction_count or 0)

            counts = s.get_behavior_counts()
            durations = s.get_behavior_durations()

            for behavior, count in counts.items():
                aggregated_counts[behavior] = aggregated_counts.get(behavior, 0) + count
            for behavior, duration in durations.items():
                aggregated_durations[behavior] = aggregated_durations.get(behavior, 0) + duration

            session_list.append(s.to_dict())

        n = len(sessions)
        return {
            "student_id": student_id,
            "total_sessions": n,
            "avg_engagement": round(total_engagement / n, 1) if n > 0 else None,
            "avg_attention": round(total_attention / n, 1) if n > 0 else None,
            "total_participation": total_participation,
            "total_distraction": total_distraction,
            "aggregated_behavior_counts": aggregated_counts,
            "aggregated_behavior_durations": aggregated_durations,
            "recent_sessions": session_list[:10],
        }

    def get_student_correlation(self, student_id: int, window_days: int = 7) -> Dict:
        """Correlate classroom engagement with quiz performance.

        Matches classroom sessions to quiz attempts within a time window.
        Maps to ICAN Ontology cross-source analysis (Sources 1+2+4).
        """
        sessions = self.models.ClassroomBehaviorSession.query.filter_by(
            student_id=student_id
        ).order_by(
            self.models.ClassroomBehaviorSession.session_date.desc()
        ).all()

        if not sessions:
            return {
                "student_id": student_id,
                "correlation": None,
                "sample_size": 0,
                "insight": "No classroom behavior data available.",
            }

        # Get quiz attempts
        attempts = self.models.QuizAttempt.query.filter_by(
            student_id=student_id,
            status='completed'
        ).all()

        if not attempts:
            return {
                "student_id": student_id,
                "correlation": None,
                "sample_size": 0,
                "insight": "No completed quiz attempts available.",
                "avg_engagement": round(
                    sum(s.engagement_score or 0 for s in sessions) / len(sessions), 1
                ),
            }

        # Match sessions to attempts within window
        pairs = []
        for session in sessions:
            if not session.session_date or not session.engagement_score:
                continue
            window_start = session.session_date - timedelta(days=window_days)
            window_end = session.session_date + timedelta(days=window_days)

            nearby_attempts = [
                a for a in attempts
                if a.completed_at and window_start <= a.completed_at <= window_end
            ]

            if nearby_attempts:
                avg_quiz_pct = sum(a.percentage for a in nearby_attempts) / len(nearby_attempts)
                pairs.append({
                    "engagement": session.engagement_score,
                    "quiz_percentage": avg_quiz_pct,
                    "session_date": session.session_date.isoformat(),
                })

        if len(pairs) < 3:
            return {
                "student_id": student_id,
                "correlation": None,
                "sample_size": len(pairs),
                "insight": "Not enough paired data points for correlation analysis.",
                "pairs": pairs,
            }

        # Compute Pearson correlation
        n = len(pairs)
        engagements = [p["engagement"] for p in pairs]
        quiz_scores = [p["quiz_percentage"] for p in pairs]

        mean_e = sum(engagements) / n
        mean_q = sum(quiz_scores) / n

        cov = sum((e - mean_e) * (q - mean_q) for e, q in zip(engagements, quiz_scores))
        std_e = (sum((e - mean_e) ** 2 for e in engagements)) ** 0.5
        std_q = (sum((q - mean_q) ** 2 for q in quiz_scores)) ** 0.5

        if std_e == 0 or std_q == 0:
            correlation = 0
        else:
            correlation = cov / (std_e * std_q)

        # Generate insight
        if correlation > 0.6:
            insight = "Strong positive correlation: higher classroom engagement is associated with better quiz performance."
        elif correlation > 0.3:
            insight = "Moderate positive correlation: classroom engagement shows some relationship with quiz scores."
        elif correlation > -0.3:
            insight = "Weak correlation: classroom engagement and quiz performance show little relationship."
        elif correlation > -0.6:
            insight = "Moderate negative correlation: further investigation recommended."
        else:
            insight = "Strong negative correlation: unusual pattern, may need review."

        return {
            "student_id": student_id,
            "correlation": round(correlation, 3),
            "sample_size": n,
            "insight": insight,
            "avg_engagement": round(mean_e, 1),
            "avg_quiz_score": round(mean_q, 1),
            "pairs": pairs,
        }

    def compute_ontology_profile(self, student_id: int) -> Dict:
        """Compute full ICAN Eduspace Ontology profile for a student.

        Combines all 8 data sources into a unified profile.
        """
        student = self.models.User.query.get(student_id)
        if not student:
            return {"error": "Student not found"}

        behavior_summary = self.get_behavior_summary(student_id)
        correlation = self.get_student_correlation(student_id)

        # Get quiz performance data (Source 2: Assessment Results)
        attempts = self.models.QuizAttempt.query.filter_by(
            student_id=student_id,
            status='completed'
        ).all()

        quiz_data = {}
        if attempts:
            scores = [a.percentage for a in attempts]
            quiz_data = {
                "total_attempts": len(attempts),
                "avg_score": round(sum(scores) / len(scores), 1),
                "best_score": round(max(scores), 1),
                "latest_score": round(scores[-1], 1) if scores else None,
            }

        # Get concept mastery (Source 2)
        masteries = self.models.ConceptMastery.query.filter_by(
            student_id=student_id
        ).all()
        mastery_data = {
            m.concept_tag: round(m.mastery_score, 2) for m in masteries
        } if masteries else {}

        return {
            "student": {
                "id": student.id,
                "name": student.name,
                "student_id": student.student_id,
            },
            "ontology_sources": {
                "1_learning_behavior": {
                    "classroom": {
                        "avg_engagement": behavior_summary.get("avg_engagement"),
                        "avg_attention": behavior_summary.get("avg_attention"),
                        "total_sessions": behavior_summary.get("total_sessions"),
                        "behavior_counts": behavior_summary.get("aggregated_behavior_counts", {}),
                    },
                    "quiz": quiz_data,
                },
                "2_assessment_results": {
                    "quiz_performance": quiz_data,
                    "concept_mastery": mastery_data,
                },
                "3_interaction_data": {
                    "classroom_participation": behavior_summary.get("total_participation", 0),
                },
                "4_emotional_behavioral": {
                    "classroom_engagement": behavior_summary.get("avg_engagement"),
                    "classroom_attention": behavior_summary.get("avg_attention"),
                    "distraction_events": behavior_summary.get("total_distraction", 0),
                },
                "5_content_metadata": {
                    "sessions_subjects": list(set(
                        s.get("subject") for s in behavior_summary.get("recent_sessions", [])
                        if s.get("subject")
                    )),
                },
                "6_teacher_analysis": {
                    "correlation": correlation,
                },
                "7_student_metadata": {
                    "id": student.id,
                    "name": student.name,
                    "student_id": student.student_id,
                    "notion_id": student.notion_id,
                },
                "8_external_reference": {
                    "notion_synced": student.notion_id is not None,
                },
            },
            "ontology_version": "ICAN_Eduspace_v1",
        }

    def analyze_behavior_report(self, report_text: str, session_data: Dict = None) -> Dict:
        """Analyze a classroom behavior report using Ollama AI.

        Sends the monitoring report to the local LLM for deeper behavioral insights.
        Maps to Ontology Source 6: Teacher Analysis (AI-augmented).

        Args:
            report_text: Full text report from the monitoring system.
            session_data: Optional metadata (monitoring_session_id, subject, etc.)

        Returns:
            Dict with AI analysis results.
        """
        api_url = self.app_config.get(
            "OLLAMA_API_URL", "http://localhost:11434/api/generate"
        )
        model = self.app_config.get("OLLAMA_MODEL", "qwen2.5:14b")
        timeout = self.app_config.get("OLLAMA_TIMEOUT", 180)

        subject = (session_data or {}).get("subject", "Unknown")

        prompt = f"""You are an educational behavior analyst for the ICAN Eduspace learning platform.

Analyze the following classroom behavior monitoring report and provide actionable insights.

REPORT:
{report_text}

Subject: {subject}

Please provide your analysis in the following format:

1. **Overall Class Engagement Summary**: Brief assessment of how engaged students were during this session.

2. **Individual Student Insights**: For each student mentioned, note:
   - Their engagement level (high/medium/low)
   - Key behaviors observed
   - Specific recommendations for improvement

3. **Behavioral Patterns**: Identify any patterns across students (e.g., widespread distraction at certain points, high participation from specific students).

4. **Recommendations for the Teacher**:
   - Teaching strategies that could improve engagement
   - Students who may need additional attention or support
   - Suggested quiz topics or difficulty adjustments based on observed attention levels

5. **Learning-Behavior Correlation Predictions**: Based on the observed behaviors, predict which students are likely to perform well or struggle on upcoming quizzes, and why.

Be concise but thorough. Focus on actionable insights that a teacher can use immediately."""

        try:
            api_response = http_requests.post(
                api_url,
                json={
                    "model": model,
                    "prompt": prompt,
                    "stream": False,
                    "options": {"temperature": 0.7, "num_predict": 2048},
                },
                timeout=timeout,
            )

            if api_response.status_code != 200:
                return {
                    "success": False,
                    "error": f"Ollama API returned status {api_response.status_code}",
                    "details": api_response.text,
                }

            result = api_response.json()
            analysis_text = result.get("response", "").strip()

            if not analysis_text:
                return {
                    "success": False,
                    "error": "AI returned empty analysis",
                }

            return {
                "success": True,
                "analysis": analysis_text,
                "model": model,
                "analyzed_at": datetime.utcnow().isoformat(),
            }

        except http_requests.Timeout:
            return {
                "success": False,
                "error": "AI analysis timed out. Ollama may be busy or the model is loading.",
            }
        except http_requests.ConnectionError:
            return {
                "success": False,
                "error": "Cannot connect to Ollama. Is the Ollama server running?",
            }
        except Exception as e:
            logger.error(f"AI report analysis failed: {e}")
            return {
                "success": False,
                "error": str(e),
            }

    def store_report_analysis(self, monitoring_session_id: str, analysis: str,
                               report_text: str = None, student_count: int = 0) -> Dict:
        """Store AI analysis from a monitoring session report.

        Updates all ClassroomBehaviorSession records for this monitoring session
        with the AI analysis text.

        Args:
            monitoring_session_id: The monitoring system's session ID.
            analysis: The AI-generated analysis text.
            report_text: Optional original report text for reference.
            student_count: Number of students in the report.

        Returns:
            Dict with success status and update count.
        """
        sessions = self.models.ClassroomBehaviorSession.query.filter_by(
            monitoring_session_id=monitoring_session_id
        ).all()

        updated = 0
        for session in sessions:
            session.ai_analysis = analysis
            updated += 1

        if updated > 0:
            self.db.session.commit()

        return {
            "success": True,
            "updated_records": updated,
            "monitoring_session_id": monitoring_session_id,
        }
