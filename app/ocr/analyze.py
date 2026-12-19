from app.ocr.ocr_engine import extract_text, DocumentError
from app.ocr.extractor import extract_fields
from app.ocr.verify import verify_documents


def analyze_document(path, claim: dict) -> dict:
    """Read a document and compare it with the submitted claim details."""
    try:
        text, method = extract_text(path)
    except DocumentError as e:
        return {"success": False, "error": str(e)}

    if len(text.strip()) < 10:
        return {"success": False,
                "error": "Document is unreadable or has no text. "
                         "Upload a clearer, straight, well-lit copy."}

    fields = extract_fields(text)
    return {
        "success": True,
        "file_path": str(path),
        "extraction_method": method,
        "extracted_text": text,
        "extracted_fields": fields,
        "verification": verify_documents(claim, fields),
    }