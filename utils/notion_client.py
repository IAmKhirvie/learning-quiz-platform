"""
Notion API client for fetching teachers and students from Notion databases.
"""

import requests
from flask import current_app


class NotionClient:
    """Client for interacting with Notion API to fetch user data."""

    BASE_URL = "https://api.notion.com/v1"
    NOTION_VERSION = "2022-06-28"

    def __init__(self, api_key=None):
        self.api_key = api_key or current_app.config.get('NOTION_API_KEY')
        self.headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
            "Notion-Version": self.NOTION_VERSION
        }

    def _query_database(self, database_id):
        """Query a Notion database and return all results."""
        url = f"{self.BASE_URL}/databases/{database_id}/query"
        all_results = []
        has_more = True
        start_cursor = None

        while has_more:
            payload = {}
            if start_cursor:
                payload["start_cursor"] = start_cursor

            try:
                response = requests.post(url, headers=self.headers, json=payload, timeout=30)
                if response.status_code != 200:
                    current_app.logger.error(f"Notion API error {response.status_code}: {response.text}")
                response.raise_for_status()
                data = response.json()

                all_results.extend(data.get("results", []))
                has_more = data.get("has_more", False)
                start_cursor = data.get("next_cursor")

            except requests.exceptions.RequestException as e:
                current_app.logger.error(f"Notion API request error: {e}")
                break

        return all_results

    def _extract_property_value(self, properties, property_name):
        """Extract a property value from Notion page properties."""
        prop = properties.get(property_name, {})
        prop_type = prop.get("type")

        if prop_type == "title":
            title_array = prop.get("title", [])
            return "".join([t.get("plain_text", "") for t in title_array])

        elif prop_type == "rich_text":
            text_array = prop.get("rich_text", [])
            return "".join([t.get("plain_text", "") for t in text_array])

        elif prop_type == "email":
            return prop.get("email", "")

        elif prop_type == "phone_number":
            return prop.get("phone_number", "")

        elif prop_type == "select":
            select = prop.get("select")
            return select.get("name", "") if select else ""

        elif prop_type == "number":
            return prop.get("number")

        return None

    def get_teachers(self, database_id=None):
        """
        Fetch teachers from Notion database.
        Returns list of dicts with 'notion_id' and 'name' (Nickname field).
        """
        db_id = database_id or current_app.config.get('NOTION_TEACHERS_DB_ID')
        if not db_id:
            current_app.logger.error("No Notion teachers database ID configured")
            return []

        results = self._query_database(db_id)
        teachers = []

        for page in results:
            properties = page.get("properties", {})
            notion_id = page.get("id", "")

            # Try to get Nickname field
            name = self._extract_property_value(properties, "Nickname")
            if not name:
                name = self._extract_property_value(properties, "nickname")
            if not name:
                # Fallback to Name or title
                name = self._extract_property_value(properties, "Name")
            if not name:
                for prop_name, prop_value in properties.items():
                    if prop_value.get("type") == "title":
                        name = self._extract_property_value(properties, prop_name)
                        break

            if name and name.strip():
                teachers.append({
                    "notion_id": notion_id,
                    "name": name.strip()
                })

        # Sort by name
        teachers.sort(key=lambda x: x["name"].lower())
        return teachers

    def get_students(self, database_id=None):
        """
        Fetch students from Notion database.
        Returns list of dicts with 'notion_id' and 'name' (Full Name field).
        """
        db_id = database_id or current_app.config.get('NOTION_STUDENTS_DB_ID')
        if not db_id:
            current_app.logger.error("No Notion students database ID configured")
            return []

        results = self._query_database(db_id)
        current_app.logger.info(f"Notion students query returned {len(results)} results")

        students = []

        for page in results:
            properties = page.get("properties", {})
            notion_id = page.get("id", "")

            # Log available properties for debugging
            if not students:  # Log only for first record
                current_app.logger.info(f"Student properties available: {list(properties.keys())}")

            # Get Full Name field (students database)
            name = self._extract_property_value(properties, "Full Name")
            if not name:
                name = self._extract_property_value(properties, "Name")
            if not name:
                name = self._extract_property_value(properties, "Nickname")
            if not name:
                name = self._extract_property_value(properties, "nickname")
            if not name:
                # Try getting the title property (whatever it's called)
                for prop_name, prop_value in properties.items():
                    if prop_value.get("type") == "title":
                        name = self._extract_property_value(properties, prop_name)
                        current_app.logger.info(f"Using title field '{prop_name}' for student")
                        break

            if name and name.strip():
                students.append({
                    "notion_id": notion_id,
                    "name": name.strip()
                })

        # Sort by name
        students.sort(key=lambda x: x["name"].lower())
        current_app.logger.info(f"Returning {len(students)} students")
        return students


def get_notion_client():
    """Factory function to get a NotionClient instance."""
    return NotionClient()
