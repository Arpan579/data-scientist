import os
import re
from datetime import datetime
from fpdf import FPDF
from langchain_core.tools import tool 

# ✅ Use absolute path so it always saves in the right place
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
GRAPHS_DIR = os.path.join(BASE_DIR, "..", "..", "frontend", "graphs")
os.makedirs(GRAPHS_DIR, exist_ok=True)


class ResearchPDF(FPDF):
    def header(self):
        self.set_font("Helvetica", "B", 12)
        self.set_text_color(50, 50, 50)
        self.cell(0, 10, "AI Research Report", new_x="LMARGIN", new_y="NEXT", align="C")
        self.ln(2)

    def footer(self):
        self.set_y(-15)
        self.set_font("Helvetica", "I", 8)
        self.cell(0, 10, f"Page {self.page_no()}", align="C")

    def add_title(self, title: str):
        self.set_font("Helvetica", "B", 18)
        self.multi_cell(0, 10, title, align="C")
        self.ln(5)

    def add_section(self, heading: str, body: str):
        self.set_font("Helvetica", "B", 13)
        self.cell(0, 8, heading, new_x="LMARGIN", new_y="NEXT")

        self.set_font("Helvetica", "", 11)
        body = re.sub(r"\*\*(.*?)\*\*", r"\1", body)
        body = re.sub(r"\*(.*?)\*", r"\1", body)
        self.multi_cell(0, 7, body.strip())
        self.ln(5)


def _parse_sections(content: str):
    sections = []
    current_heading = None
    current_body = []

    for line in content.splitlines():
        if line.startswith("## "):
            if current_heading:
                sections.append({
                    "heading": current_heading,
                    "body": "\n".join(current_body)
                })
            current_heading = line[3:].strip()
            current_body = []
        else:
            current_body.append(line)

    if current_heading:
        sections.append({
            "heading": current_heading,
            "body": "\n".join(current_body)
        })

    return sections



@tool
def generate_research_paper(topic: str) -> str:
    """Generate a research paper PDF. Returns the file path."""
    from langchain_groq import ChatGroq
    from backend.config import get_settings

    settings = get_settings()
    llm = ChatGroq(
        model="llama-3.1-8b-instant",
        api_key=settings.GROQ_API_KEY,
        temperature=0.4,
        max_tokens=800
    )

    prompt = f"""Write a research paper on "{topic}" using these sections:

## Abstract
## Introduction
## Literature Review
## Methodology
## Results and Discussion
## Conclusion
## References

Use formal academic writing.
"""
    content = llm.invoke(prompt).content

    pdf = ResearchPDF()
    pdf.add_page()
    pdf.add_title(f"Research Paper: {topic}")

    sections = _parse_sections(content)
    if not sections:
        pdf.add_section("Content", content)
    else:
        for sec in sections:
            pdf.add_section(sec["heading"], sec["body"])

    safe_name = re.sub(r"[^a-z0-9]+", "_", topic.lower())[:30]
    filename = f"research_{safe_name}_{datetime.now().strftime('%H%M%S')}.pdf"

    # ✅ Save using absolute path
    abs_filepath = os.path.join(GRAPHS_DIR, filename)
    pdf.output(abs_filepath)

    # ✅ Return relative web path
    return f"/graphs/{filename}"