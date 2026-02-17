"""
Adaptive Quiz Engine

Adjusts question difficulty based on student performance using a rolling window approach.
"""

from typing import List, Optional
from models import Question, QuestionResponse, QuizAttempt


class AdaptiveEngine:
    """Engine for adaptive difficulty adjustment in quizzes."""

    # Configuration
    WINDOW_SIZE = 3  # Number of recent questions to consider
    CORRECT_INCREMENT = 0.5  # Difficulty increase on correct answer
    INCORRECT_DECREMENT = 0.75  # Difficulty decrease on incorrect answer
    MIN_DIFFICULTY = 1
    MAX_DIFFICULTY = 5

    @staticmethod
    def get_next_difficulty(attempt: QuizAttempt) -> float:
        """
        Calculate the next question difficulty based on recent performance.

        Args:
            attempt: The current quiz attempt

        Returns:
            The recommended difficulty level (1-5)
        """
        # Get recent responses for this attempt
        responses = QuestionResponse.query.filter_by(
            attempt_id=attempt.id
        ).order_by(QuestionResponse.submitted_at.desc()).limit(
            AdaptiveEngine.WINDOW_SIZE
        ).all()

        if not responses:
            return 3.0  # Start at medium difficulty

        current_difficulty = attempt.current_difficulty or 3.0

        # Calculate adjustment based on recent performance
        for response in responses:
            if response.is_correct:
                current_difficulty += AdaptiveEngine.CORRECT_INCREMENT
            else:
                current_difficulty -= AdaptiveEngine.INCORRECT_DECREMENT

        # Clamp to valid range
        return max(
            AdaptiveEngine.MIN_DIFFICULTY,
            min(AdaptiveEngine.MAX_DIFFICULTY, current_difficulty)
        )

    @staticmethod
    def select_next_question(
        attempt: QuizAttempt,
        available_questions: List[Question],
        answered_question_ids: set
    ) -> Optional[Question]:
        """
        Select the next question based on current difficulty.

        Args:
            attempt: The current quiz attempt
            available_questions: All questions in the quiz
            answered_question_ids: Set of already-answered question IDs

        Returns:
            The next question to present, or None if all answered
        """
        target_difficulty = AdaptiveEngine.get_next_difficulty(attempt)

        # Filter out already-answered questions
        remaining = [
            q for q in available_questions
            if q.id not in answered_question_ids
        ]

        if not remaining:
            return None

        # Score questions by how close they are to target difficulty
        scored = [
            (q, abs(q.difficulty_level - target_difficulty))
            for q in remaining
        ]

        # Sort by score (lower is better)
        scored.sort(key=lambda x: x[1])

        # Return the best match
        return scored[0][0]

    @staticmethod
    def calculate_mastery_level(attempt: QuizAttempt) -> dict:
        """
        Calculate overall mastery level achieved in an adaptive quiz.

        Returns:
            Dictionary with mastery metrics
        """
        responses = attempt.responses.all()

        if not responses:
            return {
                'ceiling_reached': 1,
                'floor_reached': 1,
                'average_difficulty': 0,
                'mastery_demonstrated': False
            }

        difficulties = [r.question.difficulty_level for r in responses]
        correct_responses = [r for r in responses if r.is_correct]
        correct_difficulties = [r.question.difficulty_level for r in correct_responses]

        return {
            'ceiling_reached': max(correct_difficulties) if correct_difficulties else 1,
            'floor_reached': min(difficulties),
            'average_difficulty': sum(difficulties) / len(difficulties),
            'mastery_demonstrated': max(correct_difficulties, default=0) >= 4,
            'correct_at_high_difficulty': len([d for d in correct_difficulties if d >= 4]),
            'total_questions': len(responses),
            'correct_count': len(correct_responses)
        }


class TimedQuizEngine:
    """Engine for managing timed quizzes."""

    @staticmethod
    def is_time_expired(attempt: QuizAttempt) -> bool:
        """Check if the quiz time has expired."""
        if not attempt.quiz.time_limit:
            return False

        from datetime import datetime, timedelta

        elapsed = datetime.utcnow() - attempt.started_at
        return elapsed > timedelta(seconds=attempt.quiz.time_limit)

    @staticmethod
    def get_remaining_time(attempt: QuizAttempt) -> int:
        """Get remaining time in seconds."""
        if not attempt.quiz.time_limit:
            return -1  # No limit

        from datetime import datetime

        elapsed = (datetime.utcnow() - attempt.started_at).total_seconds()
        remaining = attempt.quiz.time_limit - elapsed

        return max(0, int(remaining))
