"""
Learning Behavior Tracker

Analyzes and aggregates learning behavior data from quiz attempts.
Supports the Digital Test Platform ontology with core learning behavior data:
- Problem-solving records (correct/incorrect, time spent)
- Hint usage and step-by-step attempts
- Retry patterns and persistence
- Concept transfer and common mistakes
- Contextual information
"""

from typing import Dict, List, Any
from collections import defaultdict
from datetime import datetime
import json
import logging
from models import (
    User, Quiz, QuizAttempt, QuestionResponse, Question, BehaviorEvent,
    ConceptMastery, Class, db
)

logger = logging.getLogger(__name__)


class BehaviorTracker:
    """Tracks and analyzes student learning behaviors."""

    @staticmethod
    def get_student_profile(student_id: int) -> Dict[str, Any]:
        """
        Generate a comprehensive learning behavior profile for a student.

        Returns:
            Dictionary containing all learning behavior metrics
        """
        attempts = QuizAttempt.query.filter_by(student_id=student_id).all()
        responses = QuestionResponse.query.join(QuizAttempt).filter(
            QuizAttempt.student_id == student_id
        ).all()
        events = BehaviorEvent.query.join(QuizAttempt).filter(
            QuizAttempt.student_id == student_id
        ).all()

        return {
            'problem_solving': BehaviorTracker._analyze_problem_solving(responses),
            'hint_usage': BehaviorTracker._analyze_hint_usage(events, responses),
            'retry_patterns': BehaviorTracker._analyze_retry_patterns(events, responses),
            'time_patterns': BehaviorTracker._analyze_time_patterns(responses, events),
            'concept_mastery': BehaviorTracker._analyze_concept_mastery(student_id),
            'persistence_score': BehaviorTracker._calculate_persistence(responses, events),
            'engagement_score': BehaviorTracker._calculate_engagement(attempts, events)
        }

    @staticmethod
    def _analyze_problem_solving(responses: List[QuestionResponse]) -> Dict:
        """Analyze problem-solving patterns."""
        if not responses:
            return {'accuracy': 0, 'avg_time': 0, 'total_questions': 0, 'correct_count': 0, 'by_difficulty': {}}

        correct = len([r for r in responses if r.is_correct])
        total = len(responses)
        total_time = sum(r.time_spent_seconds or 0 for r in responses)

        # Track accuracy by difficulty
        by_difficulty = defaultdict(lambda: {'correct': 0, 'total': 0})
        for r in responses:
            diff = r.question.difficulty_level
            by_difficulty[diff]['total'] += 1
            if r.is_correct:
                by_difficulty[diff]['correct'] += 1

        return {
            'accuracy': correct / total if total > 0 else 0,
            'avg_time': total_time / total if total > 0 else 0,
            'total_questions': total,
            'correct_count': correct,
            'by_difficulty': {
                k: v['correct'] / v['total'] if v['total'] > 0 else 0
                for k, v in by_difficulty.items()
            }
        }

    @staticmethod
    def _analyze_hint_usage(
        events: List[BehaviorEvent],
        responses: List[QuestionResponse]
    ) -> Dict:
        """Analyze hint usage patterns."""
        hint_events = [e for e in events if e.event_type == 'hint_requested']

        if not hint_events:
            return {
                'total_hints': 0,
                'questions_with_hints': 0,
                'avg_hints_per_question': 0,
                'performance_after_hint': None,
                'hint_dependency_score': 0
            }

        # Group by question
        hints_by_question = defaultdict(int)
        for e in hint_events:
            hints_by_question[e.question_id] += 1

        # Calculate performance on questions where hints were used
        hint_question_ids = set(hints_by_question.keys())
        hint_responses = [r for r in responses if r.question_id in hint_question_ids]
        correct_with_hints = len([r for r in hint_responses if r.is_correct])

        return {
            'total_hints': len(hint_events),
            'questions_with_hints': len(hints_by_question),
            'avg_hints_per_question': len(hint_events) / len(hints_by_question) if hints_by_question else 0,
            'performance_after_hint': correct_with_hints / len(hint_responses) if hint_responses else None,
            'hint_dependency_score': BehaviorTracker._calculate_hint_dependency(hints_by_question, responses)
        }

    @staticmethod
    def _calculate_hint_dependency(hints_by_question: Dict, responses: List) -> float:
        """Calculate how dependent a student is on hints (0-1, higher = more dependent)."""
        if not responses:
            return 0

        total_hints = sum(hints_by_question.values())
        total_questions = len(responses)

        # Average hints per question, normalized to 0-1 (assuming max 3 hints typically)
        return min(1.0, (total_hints / total_questions) / 3) if total_questions > 0 else 0

    @staticmethod
    def _analyze_retry_patterns(
        events: List[BehaviorEvent],
        responses: List[QuestionResponse]
    ) -> Dict:
        """Analyze retry behavior patterns."""
        retry_events = [e for e in events if e.event_type == 'retry_attempt']

        if not retry_events:
            return {
                'total_retries': 0,
                'questions_with_retries': 0,
                'max_retries_on_single_question': 0,
                'avg_retries_per_question': 0,
                'success_after_retry': None
            }

        # Group by question
        retries_by_question = defaultdict(int)
        for e in retry_events:
            retries_by_question[e.question_id] += 1

        # Analyze improvement
        retry_question_ids = set(retries_by_question.keys())
        retry_responses = [r for r in responses if r.question_id in retry_question_ids]
        correct_after_retry = len([r for r in retry_responses if r.is_correct])

        return {
            'total_retries': len(retry_events),
            'questions_with_retries': len(retries_by_question),
            'max_retries_on_single_question': max(retries_by_question.values()) if retries_by_question else 0,
            'avg_retries_per_question': len(retry_events) / len(retries_by_question) if retries_by_question else 0,
            'success_after_retry': correct_after_retry / len(retry_responses) if retry_responses else None
        }

    @staticmethod
    def _analyze_time_patterns(
        responses: List[QuestionResponse],
        events: List[BehaviorEvent]
    ) -> Dict:
        """Analyze time-related patterns."""
        if not responses:
            return {
                'avg_time_per_question': 0,
                'time_variance': 0,
                'rush_detection': False,
                'pause_count': 0
            }

        times = [r.time_spent_seconds or 0 for r in responses]
        avg_time = sum(times) / len(times)

        # Calculate variance
        variance = sum((t - avg_time) ** 2 for t in times) / len(times)

        # Detect rushing (less than 5 seconds average)
        rush_detection = avg_time < 5

        # Count significant pauses
        pause_events = [e for e in events if e.event_type == 'pause_detected']

        # Detect focus loss patterns
        focus_lost_count = len([e for e in events if e.event_type == 'focus_lost'])

        return {
            'avg_time_per_question': avg_time,
            'time_variance': variance,
            'min_time': min(times) if times else 0,
            'max_time': max(times) if times else 0,
            'rush_detection': rush_detection,
            'pause_count': len(pause_events),
            'focus_lost_count': focus_lost_count,
            'total_time': sum(times)
        }

    @staticmethod
    def _analyze_concept_mastery(student_id: int) -> Dict:
        """Analyze concept mastery patterns."""
        mastery_records = ConceptMastery.query.filter_by(student_id=student_id).all()

        if not mastery_records:
            return {
                'concepts_tracked': 0,
                'strong_concepts': [],
                'weak_concepts': [],
                'average_mastery': 0,
                'mastery_distribution': {'high': 0, 'medium': 0, 'low': 0}
            }

        # Categorize concepts
        strong = [m.concept_tag for m in mastery_records if m.mastery_score >= 0.8]
        weak = [m.concept_tag for m in mastery_records if m.mastery_score < 0.5]
        avg_mastery = sum(m.mastery_score for m in mastery_records) / len(mastery_records)

        return {
            'concepts_tracked': len(mastery_records),
            'strong_concepts': strong,
            'weak_concepts': weak,
            'average_mastery': avg_mastery,
            'mastery_distribution': {
                'high': len([m for m in mastery_records if m.mastery_score >= 0.8]),
                'medium': len([m for m in mastery_records if 0.5 <= m.mastery_score < 0.8]),
                'low': len([m for m in mastery_records if m.mastery_score < 0.5])
            }
        }

    @staticmethod
    def _calculate_persistence(
        responses: List[QuestionResponse],
        events: List[BehaviorEvent]
    ) -> float:
        """
        Calculate a persistence score (0-1) based on retry behavior and completion.

        Higher score = more persistent learner
        """
        if not responses:
            return 0

        # Factors:
        # 1. Retry rate (using retries is a sign of persistence)
        retry_events = [e for e in events if e.event_type == 'retry_attempt']
        retry_factor = min(1.0, len(retry_events) / (len(responses) * 0.5)) if responses else 0

        # 2. Completion rate (finishing difficult questions)
        completed = len([r for r in responses if r.submitted_at is not None])
        completion_factor = completed / len(responses) if responses else 0

        # 3. Not giving up (hint-then-answer vs abandon)
        hint_events = [e for e in events if e.event_type == 'hint_requested']
        if hint_events:
            hints_followed_by_answer = len([r for r in responses if r.hints_used > 0])
            follow_through = hints_followed_by_answer / len(hint_events)
        else:
            follow_through = 1.0

        # Weighted average
        return (retry_factor * 0.3 + completion_factor * 0.4 + follow_through * 0.3)

    @staticmethod
    def _calculate_engagement(
        attempts: List[QuizAttempt],
        events: List[BehaviorEvent]
    ) -> float:
        """
        Calculate an engagement score (0-1).

        Higher score = more engaged learner
        """
        if not attempts:
            return 0

        # Factors:
        # 1. Quiz completion rate
        completed = len([a for a in attempts if a.status == 'completed'])
        completion_rate = completed / len(attempts)

        # 2. Focus maintained (low focus_lost events)
        focus_lost = len([e for e in events if e.event_type == 'focus_lost'])
        focus_score = max(0, 1 - (focus_lost / (len(attempts) * 5))) if attempts else 0

        # 3. Consistent activity (not abandoning)
        abandoned = len([a for a in attempts if a.status == 'abandoned'])
        abandon_penalty = abandoned / len(attempts) if attempts else 0

        return max(0, min(1, (completion_rate * 0.5 + focus_score * 0.3 - abandon_penalty * 0.2)))

    @staticmethod
    def export_student_data(student_id: int, format: str = 'json') -> Any:
        """
        Export all learning behavior data for a student.

        Args:
            student_id: The student's ID
            format: 'json' or 'csv'

        Returns:
            Exported data in the requested format
        """
        profile = BehaviorTracker.get_student_profile(student_id)

        if format == 'json':
            import json
            return json.dumps(profile, indent=2, default=str)

        elif format == 'csv':
            # Flatten the profile for CSV
            rows = []
            for category, data in profile.items():
                if isinstance(data, dict):
                    for key, value in data.items():
                        rows.append({
                            'category': category,
                            'metric': key,
                            'value': str(value)
                        })
                else:
                    rows.append({
                        'category': category,
                        'metric': category,
                        'value': str(data)
                    })

            import csv
            from io import StringIO
            output = StringIO()
            writer = csv.DictWriter(output, fieldnames=['category', 'metric', 'value'])
            writer.writeheader()
            writer.writerows(rows)
            return output.getvalue()

        return profile

    @staticmethod
    def get_class_analytics(class_id: int) -> Dict[str, Any]:
        """
        Generate comprehensive learning analytics for an entire class.

        Returns analytics aligned with the Digital Test Platform ontology:
        - Problem-solving records
        - Hint usage patterns
        - Retry patterns and persistence
        - Concept transfer and common mistakes
        - Contextual information
        """
        # Get all students in the class
        class_obj = Class.query.get(class_id)
        if not class_obj:
            return {'error': 'Class not found'}

        students = class_obj.students.all()
        student_ids = [s.id for s in students]

        if not student_ids:
            return {
                'class_name': class_obj.name,
                'student_count': 0,
                'message': 'No students in this class'
            }

        # Get all attempts for class students
        attempts = QuizAttempt.query.filter(
            QuizAttempt.student_id.in_(student_ids)
        ).all()

        # Get all responses
        responses = QuestionResponse.query.join(QuizAttempt).filter(
            QuizAttempt.student_id.in_(student_ids)
        ).all()

        # Get all behavior events
        events = BehaviorEvent.query.join(QuizAttempt).filter(
            QuizAttempt.student_id.in_(student_ids)
        ).all()

        return {
            'class_info': {
                'id': class_id,
                'name': class_obj.name,
                'grade_level': class_obj.grade_level,
                'student_count': len(students)
            },
            'problem_solving': BehaviorTracker._class_problem_solving(responses, students),
            'hint_usage': BehaviorTracker._class_hint_analysis(events, responses),
            'retry_patterns': BehaviorTracker._class_retry_analysis(events, responses),
            'common_mistakes': BehaviorTracker._analyze_common_mistakes(responses),
            'concept_transfer': BehaviorTracker._analyze_concept_transfer(student_ids),
            'persistence_metrics': BehaviorTracker._class_persistence(responses, events, students),
            'contextual_insights': BehaviorTracker._contextual_analysis(attempts, responses),
            'student_rankings': BehaviorTracker._rank_students(student_ids)
        }

    @staticmethod
    def _class_problem_solving(responses: List, students: List) -> Dict:
        """Analyze class-wide problem-solving patterns."""
        if not responses:
            return {'overall_accuracy': 0, 'avg_time': 0}

        correct = len([r for r in responses if r.is_correct])
        total = len(responses)
        total_time = sum(r.time_spent_seconds or 0 for r in responses)

        # By difficulty level
        by_difficulty = defaultdict(lambda: {'correct': 0, 'total': 0, 'time': 0})
        for r in responses:
            if r.question:
                diff = r.question.difficulty_level or 1
                by_difficulty[diff]['total'] += 1
                by_difficulty[diff]['time'] += r.time_spent_seconds or 0
                if r.is_correct:
                    by_difficulty[diff]['correct'] += 1

        # By question type
        by_type = defaultdict(lambda: {'correct': 0, 'total': 0})
        for r in responses:
            if r.question:
                q_type = r.question.question_type
                by_type[q_type]['total'] += 1
                if r.is_correct:
                    by_type[q_type]['correct'] += 1

        return {
            'overall_accuracy': round((correct / total * 100) if total > 0 else 0, 1),
            'total_questions_answered': total,
            'correct_answers': correct,
            'avg_time_per_question': round(total_time / total if total > 0 else 0, 1),
            'total_time_spent_minutes': round(total_time / 60, 1),
            'by_difficulty': {
                k: {
                    'accuracy': round((v['correct'] / v['total'] * 100) if v['total'] > 0 else 0, 1),
                    'avg_time': round(v['time'] / v['total'] if v['total'] > 0 else 0, 1),
                    'total_questions': v['total']
                }
                for k, v in sorted(by_difficulty.items())
            },
            'by_question_type': {
                k: {
                    'accuracy': round((v['correct'] / v['total'] * 100) if v['total'] > 0 else 0, 1),
                    'total_questions': v['total']
                }
                for k, v in by_type.items()
            }
        }

    @staticmethod
    def _class_hint_analysis(events: List, responses: List) -> Dict:
        """Analyze class-wide hint usage patterns."""
        hint_events = [e for e in events if e.event_type == 'hint_requested']

        if not hint_events:
            return {'total_hints': 0, 'students_using_hints': 0}

        # Get unique students using hints
        students_with_hints = set()
        for e in hint_events:
            if e.attempt:
                students_with_hints.add(e.attempt.student_id)

        # Performance correlation
        hint_question_ids = set(e.question_id for e in hint_events if e.question_id)
        hint_responses = [r for r in responses if r.question_id in hint_question_ids]
        correct_with_hints = len([r for r in hint_responses if r.is_correct])

        return {
            'total_hints_requested': len(hint_events),
            'students_using_hints': len(students_with_hints),
            'questions_with_hint_requests': len(hint_question_ids),
            'avg_hints_per_student': round(len(hint_events) / len(students_with_hints), 1) if students_with_hints else 0,
            'success_rate_after_hints': round((correct_with_hints / len(hint_responses) * 100) if hint_responses else 0, 1),
            'hint_dependency_indicator': 'High' if len(hint_events) > len(responses) * 0.5 else 'Moderate' if len(hint_events) > len(responses) * 0.2 else 'Low'
        }

    @staticmethod
    def _class_retry_analysis(events: List, responses: List) -> Dict:
        """Analyze class-wide retry patterns."""
        answer_changes = [e for e in events if e.event_type == 'answer_changed']
        retry_events = [e for e in events if e.event_type == 'retry_attempt']

        return {
            'total_answer_changes': len(answer_changes),
            'total_retry_attempts': len(retry_events),
            'persistence_indicator': 'High' if len(retry_events) > len(responses) * 0.1 else 'Low',
            'self_correction_rate': round(len(answer_changes) / len(responses) * 100 if responses else 0, 1)
        }

    @staticmethod
    def _analyze_common_mistakes(responses: List) -> Dict:
        """Identify common mistakes and misconceptions."""
        if not responses:
            return {'no_data': True}

        # Track incorrect answers by question
        mistakes_by_question = defaultdict(list)
        mistakes_by_concept = defaultdict(int)

        for r in responses:
            if not r.is_correct and r.question:
                q = r.question
                mistakes_by_question[q.id].append({
                    'question_text': q.get_content().get('question', '')[:100],
                    'student_answer': r.get_student_answer(),
                    'correct_answer': q.get_correct_answer()
                })

                # Track by concept
                concepts = q.get_concept_tags() or []
                for concept in concepts:
                    mistakes_by_concept[concept] += 1

        # Find most problematic questions
        problem_questions = sorted(
            mistakes_by_question.items(),
            key=lambda x: len(x[1]),
            reverse=True
        )[:5]

        # Find most challenging concepts
        challenging_concepts = sorted(
            mistakes_by_concept.items(),
            key=lambda x: x[1],
            reverse=True
        )[:5]

        return {
            'total_incorrect_responses': len([r for r in responses if not r.is_correct]),
            'most_missed_questions': [
                {
                    'question_id': q_id,
                    'miss_count': len(mistakes),
                    'sample_question': mistakes[0]['question_text'] if mistakes else ''
                }
                for q_id, mistakes in problem_questions
            ],
            'challenging_concepts': [
                {'concept': c, 'mistake_count': count}
                for c, count in challenging_concepts
            ]
        }

    @staticmethod
    def _analyze_concept_transfer(student_ids: List[int]) -> Dict:
        """Analyze concept mastery and transfer across the class."""
        all_mastery = ConceptMastery.query.filter(
            ConceptMastery.student_id.in_(student_ids)
        ).all()

        if not all_mastery:
            return {'no_data': True}

        # Aggregate by concept
        concept_scores = defaultdict(list)
        for m in all_mastery:
            concept_scores[m.concept_tag].append(m.mastery_score)

        # Calculate class averages
        concept_averages = {
            concept: {
                'avg_mastery': round(sum(scores) / len(scores) * 100, 1),
                'students_tracked': len(scores),
                'high_mastery_count': len([s for s in scores if s >= 0.8]),
                'low_mastery_count': len([s for s in scores if s < 0.5])
            }
            for concept, scores in concept_scores.items()
        }

        # Sort by average mastery
        sorted_concepts = sorted(
            concept_averages.items(),
            key=lambda x: x[1]['avg_mastery']
        )

        return {
            'total_concepts_tracked': len(concept_scores),
            'strongest_concepts': [
                {'concept': c, **data}
                for c, data in sorted_concepts[-5:][::-1]
            ],
            'weakest_concepts': [
                {'concept': c, **data}
                for c, data in sorted_concepts[:5]
            ],
            'mastery_distribution': {
                'high': len([m for m in all_mastery if m.mastery_score >= 0.8]),
                'medium': len([m for m in all_mastery if 0.5 <= m.mastery_score < 0.8]),
                'low': len([m for m in all_mastery if m.mastery_score < 0.5])
            }
        }

    @staticmethod
    def _class_persistence(responses: List, events: List, students: List) -> Dict:
        """Calculate class-wide persistence metrics."""
        if not students:
            return {'avg_persistence': 0}

        # Calculate individual persistence scores
        persistence_scores = []
        for student in students:
            student_responses = [r for r in responses if r.attempt and r.attempt.student_id == student.id]
            student_events = [e for e in events if e.attempt and e.attempt.student_id == student.id]

            if student_responses:
                score = BehaviorTracker._calculate_persistence(student_responses, student_events)
                persistence_scores.append(score)

        avg_persistence = sum(persistence_scores) / len(persistence_scores) if persistence_scores else 0

        return {
            'avg_persistence_score': round(avg_persistence * 100, 1),
            'high_persistence_students': len([s for s in persistence_scores if s >= 0.7]),
            'moderate_persistence_students': len([s for s in persistence_scores if 0.4 <= s < 0.7]),
            'low_persistence_students': len([s for s in persistence_scores if s < 0.4]),
            'persistence_indicator': 'High' if avg_persistence >= 0.7 else 'Moderate' if avg_persistence >= 0.4 else 'Needs Improvement'
        }

    @staticmethod
    def _contextual_analysis(attempts: List, responses: List) -> Dict:
        """Analyze contextual factors in learning."""
        if not attempts:
            return {'no_data': True}

        # Time of day analysis
        time_slots = {'morning': 0, 'afternoon': 0, 'evening': 0}
        for a in attempts:
            if a.started_at:
                hour = a.started_at.hour
                if 6 <= hour < 12:
                    time_slots['morning'] += 1
                elif 12 <= hour < 18:
                    time_slots['afternoon'] += 1
                else:
                    time_slots['evening'] += 1

        # Completion patterns
        completed = len([a for a in attempts if a.status == 'completed'])
        abandoned = len([a for a in attempts if a.status == 'abandoned'])
        in_progress = len([a for a in attempts if a.status == 'in_progress'])

        # Average duration
        durations = []
        for a in attempts:
            if a.started_at and a.completed_at:
                duration = (a.completed_at - a.started_at).total_seconds() / 60
                durations.append(duration)

        return {
            'total_attempts': len(attempts),
            'completion_rate': round(completed / len(attempts) * 100, 1) if attempts else 0,
            'abandonment_rate': round(abandoned / len(attempts) * 100, 1) if attempts else 0,
            'in_progress_count': in_progress,
            'avg_duration_minutes': round(sum(durations) / len(durations), 1) if durations else 0,
            'preferred_time_slots': time_slots,
            'most_active_time': max(time_slots.items(), key=lambda x: x[1])[0] if any(time_slots.values()) else 'N/A'
        }

    @staticmethod
    def _rank_students(student_ids: List[int]) -> List[Dict]:
        """Rank students by overall performance."""
        rankings = []

        for student_id in student_ids:
            student = User.query.get(student_id)
            if not student:
                continue

            attempts = QuizAttempt.query.filter_by(student_id=student_id, status='completed').all()

            if not attempts:
                rankings.append({
                    'student_id': student_id,
                    'student_name': student.name,
                    'avg_score': 0,
                    'quizzes_completed': 0,
                    'total_points': 0
                })
                continue

            total_score = sum(a.score or 0 for a in attempts)
            total_max = sum(a.max_score or 0 for a in attempts)

            rankings.append({
                'student_id': student_id,
                'student_name': student.name,
                'avg_score': round((total_score / total_max * 100) if total_max > 0 else 0, 1),
                'quizzes_completed': len(attempts),
                'total_points': total_score
            })

        # Sort by average score
        rankings.sort(key=lambda x: x['avg_score'], reverse=True)

        # Add rank
        for i, r in enumerate(rankings):
            r['rank'] = i + 1

        return rankings

    @staticmethod
    def generate_ai_insights(class_id: int) -> Dict[str, Any]:
        """
        Generate AI-powered insights for class learning behavior.
        Uses the Ollama API to analyze patterns and provide recommendations.
        """
        from flask import current_app
        import requests as http_requests

        analytics = BehaviorTracker.get_class_analytics(class_id)

        if 'error' in analytics or analytics.get('student_count', 0) == 0:
            return {'error': 'Insufficient data for AI analysis'}

        # Prepare summary for AI
        summary = f"""
        Class: {analytics['class_info']['name']}
        Students: {analytics['class_info']['student_count']}
        Grade Level: {analytics['class_info'].get('grade_level', 'N/A')}

        Problem Solving:
        - Overall Accuracy: {analytics['problem_solving']['overall_accuracy']}%
        - Total Questions Answered: {analytics['problem_solving']['total_questions_answered']}
        - Average Time per Question: {analytics['problem_solving']['avg_time_per_question']}s

        Hint Usage:
        - Total Hints Requested: {analytics['hint_usage'].get('total_hints_requested', 0)}
        - Students Using Hints: {analytics['hint_usage'].get('students_using_hints', 0)}
        - Hint Dependency: {analytics['hint_usage'].get('hint_dependency_indicator', 'Unknown')}

        Persistence:
        - Average Persistence Score: {analytics['persistence_metrics']['avg_persistence_score']}%
        - Indicator: {analytics['persistence_metrics']['persistence_indicator']}

        Common Mistakes:
        - Challenging Concepts: {', '.join([c['concept'] for c in analytics['common_mistakes'].get('challenging_concepts', [])])}

        Context:
        - Completion Rate: {analytics['contextual_insights'].get('completion_rate', 0)}%
        - Most Active Time: {analytics['contextual_insights'].get('most_active_time', 'N/A')}
        """

        prompt = f"""As an educational analyst, analyze this class learning behavior data and provide insights.

        {summary}

        Provide your analysis in the following format:
        1. STRENGTHS: What is this class doing well?
        2. AREAS FOR IMPROVEMENT: What areas need attention?
        3. RECOMMENDATIONS: Specific actionable recommendations for the teacher.
        4. STUDENT SUPPORT: Which types of students might need additional support?
        5. TEACHING STRATEGIES: Suggested teaching strategies based on the data.

        Keep your response concise and actionable.
        """

        try:
            api_url = current_app.config.get('OLLAMA_API_URL', 'http://localhost:11434/api/generate')
            model = current_app.config.get('OLLAMA_MODEL', 'qwen2.5:14b')
            timeout = current_app.config.get('OLLAMA_TIMEOUT', 180)

            response = http_requests.post(
                api_url,
                json={
                    'model': model,
                    'prompt': prompt,
                    'stream': False
                },
                timeout=timeout
            )

            if response.status_code == 200:
                result = response.json()
                ai_insights = result.get('response', '').strip()

                return {
                    'raw_analytics': analytics,
                    'ai_analysis': ai_insights,
                    'generated_at': datetime.utcnow().isoformat()
                }
            else:
                logger.warning(f"AI analysis request failed: {response.status_code}")
                return {
                    'raw_analytics': analytics,
                    'ai_analysis': None,
                    'error': 'AI analysis unavailable'
                }

        except Exception as e:
            logger.error(f"Error generating AI insights: {e}")
            return {
                'raw_analytics': analytics,
                'ai_analysis': None,
                'error': str(e)
            }

    @staticmethod
    def export_class_data(class_id: int, format: str = 'json') -> Any:
        """
        Export comprehensive learning behavior data for a class.

        Aligned with Digital Test Platform ontology:
        - Problem-solving records
        - Hint usage and step-by-step attempts
        - Retry patterns and persistence
        - Concept transfer and common mistakes
        - Contextual information
        """
        analytics = BehaviorTracker.get_class_analytics(class_id)

        if format == 'json':
            return json.dumps(analytics, indent=2, default=str)

        elif format == 'csv':
            import csv
            from io import StringIO

            # Flatten for CSV export
            rows = []

            # Add class info
            for key, value in analytics.get('class_info', {}).items():
                rows.append({
                    'category': 'class_info',
                    'metric': key,
                    'value': str(value)
                })

            # Add problem solving metrics
            ps = analytics.get('problem_solving', {})
            for key, value in ps.items():
                if not isinstance(value, dict):
                    rows.append({
                        'category': 'problem_solving',
                        'metric': key,
                        'value': str(value)
                    })

            # Add hint usage
            hu = analytics.get('hint_usage', {})
            for key, value in hu.items():
                if not isinstance(value, dict):
                    rows.append({
                        'category': 'hint_usage',
                        'metric': key,
                        'value': str(value)
                    })

            # Add retry patterns
            rp = analytics.get('retry_patterns', {})
            for key, value in rp.items():
                rows.append({
                    'category': 'retry_patterns',
                    'metric': key,
                    'value': str(value)
                })

            # Add persistence metrics
            pm = analytics.get('persistence_metrics', {})
            for key, value in pm.items():
                rows.append({
                    'category': 'persistence',
                    'metric': key,
                    'value': str(value)
                })

            # Add contextual insights
            ci = analytics.get('contextual_insights', {})
            for key, value in ci.items():
                if not isinstance(value, dict):
                    rows.append({
                        'category': 'contextual',
                        'metric': key,
                        'value': str(value)
                    })

            output = StringIO()
            writer = csv.DictWriter(output, fieldnames=['category', 'metric', 'value'])
            writer.writeheader()
            writer.writerows(rows)
            return output.getvalue()

        return analytics

    @staticmethod
    def get_class_concept_mastery(student_id: int, class_id: int) -> Dict[str, Any]:
        """
        Get concept mastery for a specific student within a specific class.
        Returns mastery data grouped by concepts from quizzes in this class.
        """
        # Get quizzes from this class
        quizzes = Quiz.query.filter_by(class_id=class_id, is_published=True).all()
        if not quizzes:
            return {'concepts': [], 'summary': {'total': 0, 'mastered': 0, 'learning': 0, 'needs_work': 0}}

        quiz_ids = [q.id for q in quizzes]

        # Get all questions from these quizzes
        questions = Question.query.filter(Question.quiz_id.in_(quiz_ids)).all()

        # Collect all concept tags from these questions
        class_concepts = set()
        for q in questions:
            try:
                tags = q.get_concept_tags()
                if tags:
                    class_concepts.update(tags)
            except:
                pass

        if not class_concepts:
            return {'concepts': [], 'summary': {'total': 0, 'mastered': 0, 'learning': 0, 'needs_work': 0}}

        # Get student's mastery for these concepts
        masteries = ConceptMastery.query.filter(
            ConceptMastery.student_id == student_id,
            ConceptMastery.concept_tag.in_(class_concepts)
        ).all()

        mastery_map = {m.concept_tag: m for m in masteries}

        # Build result with all class concepts
        concepts_data = []
        summary = {'total': len(class_concepts), 'mastered': 0, 'learning': 0, 'needs_work': 0}

        for concept in sorted(class_concepts):
            mastery = mastery_map.get(concept)
            if mastery:
                score = round(mastery.mastery_score * 100, 1)
                correct = mastery.correct_count or 0
                total = mastery.total_count or 0
            else:
                score = 0
                correct = 0
                total = 0

            # Categorize
            if score >= 80:
                status = 'mastered'
                summary['mastered'] += 1
            elif score >= 50:
                status = 'learning'
                summary['learning'] += 1
            else:
                status = 'needs_work'
                summary['needs_work'] += 1

            concepts_data.append({
                'concept': concept,
                'score': score,
                'correct': correct,
                'total': total,
                'status': status
            })

        # Sort by score (lowest first to highlight areas needing work)
        concepts_data.sort(key=lambda x: x['score'])

        return {
            'concepts': concepts_data,
            'summary': summary
        }
