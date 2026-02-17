"""
Pagination utilities for the Learning Quiz Platform.
Provides helpers for paginating database queries and API responses.
"""

from flask import request, url_for, current_app
from math import ceil


class Pagination:
    """
    Pagination helper class for database queries.

    Usage:
        query = User.query.filter(User.role == 'student')
        pagination = Pagination(query, page=1, per_page=20)

        items = pagination.items
        total = pagination.total
        has_next = pagination.has_next
    """

    def __init__(self, query, page=None, per_page=None, max_per_page=None):
        """
        Initialize pagination.

        Args:
            query: SQLAlchemy query object
            page: Current page number (1-indexed)
            per_page: Items per page
            max_per_page: Maximum allowed items per page
        """
        self.query = query

        # Get configuration defaults
        default_per_page = current_app.config.get('DEFAULT_PAGE_SIZE', 20)
        config_max_per_page = current_app.config.get('MAX_PAGE_SIZE', 100)

        # Parse page from request if not provided
        if page is None:
            page = request.args.get('page', 1, type=int)

        # Parse per_page from request if not provided
        if per_page is None:
            per_page = request.args.get('per_page', default_per_page, type=int)

        # Set max per page
        if max_per_page is None:
            max_per_page = config_max_per_page

        # Validate and clamp values
        self.page = max(1, page)
        self.per_page = min(max(1, per_page), max_per_page)
        self.max_per_page = max_per_page

        # Calculate total count (cache it to avoid multiple queries)
        self._total = None
        self._items = None

    @property
    def total(self):
        """Get total number of items."""
        if self._total is None:
            self._total = self.query.count()
        return self._total

    @property
    def pages(self):
        """Get total number of pages."""
        if self.per_page == 0:
            return 0
        return ceil(self.total / self.per_page)

    @property
    def items(self):
        """Get items for current page."""
        if self._items is None:
            offset = (self.page - 1) * self.per_page
            self._items = self.query.offset(offset).limit(self.per_page).all()
        return self._items

    @property
    def has_prev(self):
        """Check if there is a previous page."""
        return self.page > 1

    @property
    def has_next(self):
        """Check if there is a next page."""
        return self.page < self.pages

    @property
    def prev_num(self):
        """Get previous page number."""
        return self.page - 1 if self.has_prev else None

    @property
    def next_num(self):
        """Get next page number."""
        return self.page + 1 if self.has_next else None

    def iter_pages(self, left_edge=2, left_current=2, right_current=3, right_edge=2):
        """
        Iterate over page numbers for building pagination UI.

        Yields page numbers with None for gaps.

        Example for page 5 of 10:
        [1, 2, None, 3, 4, 5, 6, 7, None, 9, 10]
        """
        last = 0
        for num in range(1, self.pages + 1):
            if (num <= left_edge or
                (self.page - left_current <= num <= self.page + right_current) or
                num > self.pages - right_edge):
                if last + 1 != num:
                    yield None
                yield num
                last = num

    def to_dict(self, endpoint=None, **kwargs):
        """
        Convert pagination to dictionary for API responses.

        Args:
            endpoint: Flask endpoint for building URLs
            **kwargs: Additional URL parameters

        Returns:
            Dict with pagination metadata and links
        """
        result = {
            'page': self.page,
            'per_page': self.per_page,
            'total': self.total,
            'pages': self.pages,
            'has_prev': self.has_prev,
            'has_next': self.has_next,
        }

        if endpoint:
            base_params = {**kwargs, 'per_page': self.per_page}

            if self.has_prev:
                result['prev_url'] = url_for(endpoint, page=self.prev_num, **base_params)
            if self.has_next:
                result['next_url'] = url_for(endpoint, page=self.next_num, **base_params)

            result['first_url'] = url_for(endpoint, page=1, **base_params)
            result['last_url'] = url_for(endpoint, page=self.pages, **base_params) if self.pages > 0 else None

        return result


def paginate_query(query, page=None, per_page=None, max_per_page=None):
    """
    Convenience function to paginate a query.

    Args:
        query: SQLAlchemy query object
        page: Current page (defaults to request arg 'page')
        per_page: Items per page (defaults to request arg 'per_page')
        max_per_page: Maximum items per page

    Returns:
        Pagination object
    """
    return Pagination(query, page=page, per_page=per_page, max_per_page=max_per_page)


def get_pagination_args():
    """
    Get pagination arguments from request.

    Returns:
        Tuple of (page, per_page)
    """
    default_per_page = current_app.config.get('DEFAULT_PAGE_SIZE', 20)
    max_per_page = current_app.config.get('MAX_PAGE_SIZE', 100)

    page = request.args.get('page', 1, type=int)
    per_page = request.args.get('per_page', default_per_page, type=int)

    # Validate
    page = max(1, page)
    per_page = min(max(1, per_page), max_per_page)

    return page, per_page


def paginated_response(items, pagination, serializer=None):
    """
    Create a paginated API response.

    Args:
        items: List of items to include
        pagination: Pagination object
        serializer: Optional function to serialize each item

    Returns:
        Dict ready for jsonify
    """
    if serializer:
        items = [serializer(item) for item in items]

    return {
        'items': items,
        'pagination': {
            'page': pagination.page,
            'per_page': pagination.per_page,
            'total': pagination.total,
            'pages': pagination.pages,
            'has_prev': pagination.has_prev,
            'has_next': pagination.has_next,
        }
    }


class CursorPagination:
    """
    Cursor-based pagination for more efficient large dataset handling.

    Uses a cursor (typically the ID of the last item) instead of
    page numbers for better performance with large datasets.
    """

    def __init__(self, query, cursor_field='id', per_page=None):
        """
        Initialize cursor pagination.

        Args:
            query: SQLAlchemy query object
            cursor_field: Field to use as cursor (default: 'id')
            per_page: Items per page
        """
        self.query = query
        self.cursor_field = cursor_field

        default_per_page = current_app.config.get('DEFAULT_PAGE_SIZE', 20)
        max_per_page = current_app.config.get('MAX_PAGE_SIZE', 100)

        if per_page is None:
            per_page = request.args.get('per_page', default_per_page, type=int)

        self.per_page = min(max(1, per_page), max_per_page)

        # Get cursor from request
        self.cursor = request.args.get('cursor', type=int)

    def get_items(self, model_class):
        """
        Get items starting from cursor.

        Args:
            model_class: SQLAlchemy model class

        Returns:
            List of items
        """
        query = self.query

        if self.cursor:
            cursor_column = getattr(model_class, self.cursor_field)
            query = query.filter(cursor_column > self.cursor)

        # Order by cursor field and get one extra to check for next page
        cursor_column = getattr(model_class, self.cursor_field)
        items = query.order_by(cursor_column).limit(self.per_page + 1).all()

        self.has_next = len(items) > self.per_page
        if self.has_next:
            items = items[:-1]

        self.next_cursor = getattr(items[-1], self.cursor_field) if items else None

        return items

    def to_dict(self):
        """Convert to dictionary for API response."""
        return {
            'per_page': self.per_page,
            'cursor': self.cursor,
            'next_cursor': self.next_cursor if hasattr(self, 'next_cursor') else None,
            'has_next': self.has_next if hasattr(self, 'has_next') else False,
        }
