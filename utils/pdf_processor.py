"""
PDF Processing and Report Generation Utilities
"""

import pdfplumber
import io
import json
import logging
from datetime import datetime
from typing import Dict, List, Any, Optional

logger = logging.getLogger(__name__)


class PDFProcessor:
    """Process PDF files and extract text content."""

    @staticmethod
    def extract_text_from_pdf(pdf_file) -> str:
        """
        Extract all text content from a PDF file.

        Args:
            pdf_file: File object or path to PDF

        Returns:
            Extracted text as string
        """
        try:
            text_content = []

            with pdfplumber.open(pdf_file) as pdf:
                for page_num, page in enumerate(pdf.pages, 1):
                    page_text = page.extract_text()
                    if page_text:
                        text_content.append(f"--- Page {page_num} ---\n{page_text}")

            return "\n\n".join(text_content)
        except Exception as e:
            logger.error(f"Error extracting PDF text: {e}")
            raise ValueError(f"Could not read PDF file: {str(e)}")

    @staticmethod
    def extract_text_with_structure(pdf_file) -> Dict[str, Any]:
        """
        Extract text with page structure information.

        Returns:
            Dictionary with pages and metadata
        """
        try:
            result = {
                'pages': [],
                'total_pages': 0,
                'total_characters': 0
            }

            with pdfplumber.open(pdf_file) as pdf:
                result['total_pages'] = len(pdf.pages)

                for page_num, page in enumerate(pdf.pages, 1):
                    page_text = page.extract_text() or ""
                    result['pages'].append({
                        'page_number': page_num,
                        'text': page_text,
                        'char_count': len(page_text)
                    })
                    result['total_characters'] += len(page_text)

            return result
        except Exception as e:
            logger.error(f"Error extracting PDF structure: {e}")
            raise ValueError(f"Could not read PDF file: {str(e)}")


class ReportGenerator:
    """Generate downloadable reports in various formats."""

    @staticmethod
    def generate_student_report_xlsx(student_data: Dict, attempts: List, mastery_data: List) -> io.BytesIO:
        """
        Generate Excel report for a student.

        Args:
            student_data: Student information
            attempts: List of quiz attempts
            mastery_data: Concept mastery records

        Returns:
            BytesIO object containing Excel file
        """
        from openpyxl import Workbook
        from openpyxl.styles import Font, Alignment, PatternFill, Border, Side

        wb = Workbook()

        # Student Info Sheet
        ws_info = wb.active
        ws_info.title = "Student Info"

        # Header styling
        header_font = Font(bold=True, size=12)
        header_fill = PatternFill(start_color="4F46E5", end_color="4F46E5", fill_type="solid")
        header_font_white = Font(bold=True, size=12, color="FFFFFF")

        # Student details
        ws_info['A1'] = "Student Report"
        ws_info['A1'].font = Font(bold=True, size=16)
        ws_info.merge_cells('A1:D1')

        ws_info['A3'] = "Name:"
        ws_info['B3'] = student_data.get('name', 'N/A')
        ws_info['A4'] = "Email:"
        ws_info['B4'] = student_data.get('email', 'N/A')
        ws_info['A5'] = "Student ID:"
        ws_info['B5'] = student_data.get('student_id', 'N/A')
        ws_info['A6'] = "Report Generated:"
        ws_info['B6'] = datetime.now().strftime('%Y-%m-%d %H:%M')

        for row in range(3, 7):
            ws_info[f'A{row}'].font = Font(bold=True)

        # Quiz Attempts Sheet
        ws_attempts = wb.create_sheet("Quiz Attempts")
        headers = ['Quiz Title', 'Score', 'Max Score', 'Percentage', 'Status', 'Date']

        for col, header in enumerate(headers, 1):
            cell = ws_attempts.cell(row=1, column=col, value=header)
            cell.font = header_font_white
            cell.fill = header_fill
            cell.alignment = Alignment(horizontal='center')

        for row, attempt in enumerate(attempts, 2):
            ws_attempts.cell(row=row, column=1, value=attempt.get('quiz_title', 'N/A'))
            ws_attempts.cell(row=row, column=2, value=attempt.get('score', 0))
            ws_attempts.cell(row=row, column=3, value=attempt.get('max_score', 0))

            percentage = 0
            if attempt.get('max_score', 0) > 0:
                percentage = round((attempt.get('score', 0) / attempt.get('max_score', 1)) * 100, 1)
            ws_attempts.cell(row=row, column=4, value=f"{percentage}%")
            ws_attempts.cell(row=row, column=5, value=attempt.get('status', 'N/A'))
            ws_attempts.cell(row=row, column=6, value=attempt.get('date', 'N/A'))

        # Adjust column widths
        for ws in [ws_info, ws_attempts]:
            for column in ws.columns:
                max_length = 0
                column_letter = column[0].column_letter
                for cell in column:
                    try:
                        if len(str(cell.value)) > max_length:
                            max_length = len(str(cell.value))
                    except:
                        pass
                ws.column_dimensions[column_letter].width = min(max_length + 2, 50)

        # Concept Mastery Sheet
        if mastery_data:
            ws_mastery = wb.create_sheet("Concept Mastery")
            mastery_headers = ['Concept', 'Mastery Score', 'Correct', 'Total', 'Last Updated']

            for col, header in enumerate(mastery_headers, 1):
                cell = ws_mastery.cell(row=1, column=col, value=header)
                cell.font = header_font_white
                cell.fill = header_fill

            for row, mastery in enumerate(mastery_data, 2):
                ws_mastery.cell(row=row, column=1, value=mastery.get('concept', 'N/A'))
                ws_mastery.cell(row=row, column=2, value=f"{round(mastery.get('score', 0) * 100)}%")
                ws_mastery.cell(row=row, column=3, value=mastery.get('correct', 0))
                ws_mastery.cell(row=row, column=4, value=mastery.get('total', 0))
                ws_mastery.cell(row=row, column=5, value=mastery.get('updated', 'N/A'))

        # Save to BytesIO
        output = io.BytesIO()
        wb.save(output)
        output.seek(0)
        return output

    @staticmethod
    def generate_class_report_xlsx(class_data: Dict, students: List, quiz_stats: List) -> io.BytesIO:
        """
        Generate Excel report for a class.
        """
        from openpyxl import Workbook
        from openpyxl.styles import Font, PatternFill, Alignment

        wb = Workbook()

        # Class Overview
        ws = wb.active
        ws.title = "Class Overview"

        header_fill = PatternFill(start_color="4F46E5", end_color="4F46E5", fill_type="solid")
        header_font = Font(bold=True, color="FFFFFF")

        ws['A1'] = f"Class Report: {class_data.get('name', 'N/A')}"
        ws['A1'].font = Font(bold=True, size=16)
        ws.merge_cells('A1:E1')

        ws['A3'] = "Teacher:"
        ws['B3'] = class_data.get('teacher', 'N/A')
        ws['A4'] = "Total Students:"
        ws['B4'] = len(students)
        ws['A5'] = "Generated:"
        ws['B5'] = datetime.now().strftime('%Y-%m-%d %H:%M')

        # Students Sheet
        ws_students = wb.create_sheet("Students")
        student_headers = ['Name', 'Email', 'Quizzes Completed', 'Avg Score', 'Hints Used']

        for col, header in enumerate(student_headers, 1):
            cell = ws_students.cell(row=1, column=col, value=header)
            cell.font = header_font
            cell.fill = header_fill

        for row, student in enumerate(students, 2):
            ws_students.cell(row=row, column=1, value=student.get('name', 'N/A'))
            ws_students.cell(row=row, column=2, value=student.get('email', 'N/A'))
            ws_students.cell(row=row, column=3, value=student.get('completed', 0))
            ws_students.cell(row=row, column=4, value=f"{student.get('avg_score', 0)}%")
            ws_students.cell(row=row, column=5, value=student.get('hints_used', 0))

        # Adjust columns
        for ws in wb.worksheets:
            for column in ws.columns:
                max_length = 0
                column_letter = column[0].column_letter
                for cell in column:
                    try:
                        if len(str(cell.value)) > max_length:
                            max_length = len(str(cell.value))
                    except:
                        pass
                ws.column_dimensions[column_letter].width = min(max_length + 2, 50)

        output = io.BytesIO()
        wb.save(output)
        output.seek(0)
        return output

    @staticmethod
    def generate_score_report_pdf(title: str, data: List[Dict], columns: List[str]) -> io.BytesIO:
        """
        Generate PDF score report.

        Args:
            title: Report title
            data: List of row data dictionaries
            columns: Column headers

        Returns:
            BytesIO containing PDF
        """
        from reportlab.lib import colors
        from reportlab.lib.pagesizes import letter, landscape
        from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
        from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
        from reportlab.lib.units import inch

        output = io.BytesIO()
        doc = SimpleDocTemplate(output, pagesize=landscape(letter),
                               leftMargin=0.5*inch, rightMargin=0.5*inch,
                               topMargin=0.5*inch, bottomMargin=0.5*inch)

        elements = []
        styles = getSampleStyleSheet()

        # Title
        title_style = ParagraphStyle(
            'CustomTitle',
            parent=styles['Heading1'],
            fontSize=18,
            spaceAfter=20,
            textColor=colors.HexColor('#4F46E5')
        )
        elements.append(Paragraph(title, title_style))
        elements.append(Paragraph(f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M')}", styles['Normal']))
        elements.append(Spacer(1, 20))

        # Table data
        table_data = [columns]
        for row in data:
            table_data.append([str(row.get(col.lower().replace(' ', '_'), '')) for col in columns])

        # Create table
        table = Table(table_data, repeatRows=1)
        table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#4F46E5')),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
            ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, 0), 10),
            ('BOTTOMPADDING', (0, 0), (-1, 0), 12),
            ('BACKGROUND', (0, 1), (-1, -1), colors.white),
            ('TEXTCOLOR', (0, 1), (-1, -1), colors.black),
            ('FONTNAME', (0, 1), (-1, -1), 'Helvetica'),
            ('FONTSIZE', (0, 1), (-1, -1), 9),
            ('GRID', (0, 0), (-1, -1), 1, colors.HexColor('#E5E7EB')),
            ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, colors.HexColor('#F9FAFB')]),
            ('TOPPADDING', (0, 1), (-1, -1), 6),
            ('BOTTOMPADDING', (0, 1), (-1, -1), 6),
        ]))

        elements.append(table)

        doc.build(elements)
        output.seek(0)
        return output


def generate_quiz_from_pdf_prompt(pdf_text: str, user_prompt: str, quiz_type: str = "multiple_choice") -> str:
    """
    Generate AI prompt for creating quiz from PDF content.

    Args:
        pdf_text: Extracted text from PDF
        user_prompt: Teacher's instructions (e.g., "Only chapter 1", "Focus on vocabulary")
        quiz_type: Type of quiz to generate

    Returns:
        Formatted prompt for AI
    """

    prompt = f"""You are a quiz creation assistant. Create a quiz ONLY from the content provided below.
DO NOT use any external knowledge or information not present in the provided text.
DO NOT make up facts or information that isn't explicitly stated in the content.

TEACHER'S INSTRUCTIONS: {user_prompt}

CONTENT FROM UPLOADED FILE:
---
{pdf_text[:15000]}
---

Based STRICTLY on the above content and the teacher's instructions, create a quiz with the following format:

Return a JSON object with this structure:
{{
    "title": "Quiz title based on content",
    "description": "Brief description",
    "questions": [
        {{
            "question_type": "{quiz_type}",
            "content": {{"question": "Question text from the content", "options": ["A", "B", "C", "D"]}},
            "correct_answer": "The correct option",
            "hints": "A helpful hint from the content",
            "concept_tags": "relevant,tags",
            "difficulty_level": 1-3
        }}
    ]
}}

IMPORTANT RULES:
1. ONLY create questions about information explicitly stated in the provided content
2. All answer options must come from or be derivable from the content
3. Follow the teacher's specific instructions about what to include/exclude
4. Create {quiz_type.replace('_', ' ')} questions
5. Include 5-10 questions unless teacher specifies otherwise
6. Hints should reference information from the content
7. For fill_in_blank questions, use "___" for the blank and put the answer in correct_answer

Return ONLY valid JSON, no other text."""

    return prompt
