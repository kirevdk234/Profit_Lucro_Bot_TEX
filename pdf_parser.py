import os
import pdfplumber

def _read_pdf(path: str) -> str:
    text_parts = []
    with pdfplumber.open(path) as pdf:
        for page in pdf.pages:
            text_parts.append(page.extract_text() or "")
    return "\n".join(text_parts)

def load_all_pdfs(folder: str) -> str:
    """Читает все PDF из папки и склеивает в один большой текст."""
    if not os.path.isdir(folder):
        return ""
    chunks = []
    for name in sorted(os.listdir(folder)):
        if name.lower().endswith(".pdf"):
            full = os.path.join(folder, name)
            try:
                chunks.append(_read_pdf(full))
            except Exception as e:
                print(f"[pdf_parser] Не удалось прочитать {name}: {e}")
    return "\n\n".join(chunks)
