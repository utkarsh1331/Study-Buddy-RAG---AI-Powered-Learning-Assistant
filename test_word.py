import sys
from pathlib import Path

def test_docx(file_path):
    print(f"Testing extraction for: {file_path}")
    try:
        import docx
        doc = docx.Document(str(file_path))
        full = []
        for para in doc.paragraphs:
            full.append(para.text)
        text = "\n".join(full)
        print(f"Extracted {len(text)} characters.")
        print(f"First 100 chars: {text[:100]}")
    except Exception as e:
        print(f"FAILED with error: {e}")

if __name__ == "__main__":
    if len(sys.argv) > 1:
        test_docx(Path(sys.argv[1]))
    else:
        print("Usage: python test_word.py <path_to_docx>")
