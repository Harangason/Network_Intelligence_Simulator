"""Bounded, read-only extraction for user-selected chat documents. No agent run."""
from io import BytesIO
from hashlib import sha256
from pathlib import PurePosixPath
import re
from zipfile import ZipFile, BadZipFile
from xml.etree import ElementTree

MAX_FILE_BYTES = 5 * 1024 * 1024
MAX_TEXT_CHARS = 16_000
MAX_WIZARD_TEXT_CHARS = 1_000_000
MAX_EXPANDED_BYTES = 20 * 1024 * 1024
TEXT_EXTENSIONS = {'.txt', '.md', '.csv', '.json', '.xml', '.dbc', '.arxml', '.ldf', '.asc', '.log', '.yaml', '.yml'}


class PdfScanRequired(ValueError):
    def __init__(self, pages):
        self.pages = pages
        super().__init__('PDF-Seiten ohne auslesbaren Text: ' + ', '.join(map(str, pages)))


def render_pdf_page(content, page):
    """Render one bounded page without opening paths from the document."""
    import shutil
    import subprocess

    renderer = shutil.which('pdftoppm')
    if not renderer:
        raise ValueError('Die lokale PDF-Bildauswertung ist nicht eingerichtet.')
    try:
        result = subprocess.run(
            [renderer, '-f', str(page), '-l', str(page), '-scale-to', '1600', '-png', '-singlefile', '-'],
            input=content, capture_output=True, check=True, timeout=20,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        raise ValueError(f'PDF-Seite {page} konnte nicht als Bild gelesen werden.') from exc
    if len(result.stdout) > MAX_FILE_BYTES or not result.stdout.startswith(b'\x89PNG\r\n\x1a\n'):
        raise ValueError(f'Das gerenderte Bild von PDF-Seite {page} ist ungültig oder zu groß.')
    return result.stdout


def extract_document(filename: str, content: bytes, *, complete: bool = False, scanned_pages=None) -> dict:
    name = PurePosixPath(filename.replace('\\', '/')).name[:180]
    suffix = PurePosixPath(name).suffix.lower()
    if not content:
        raise ValueError('Die Datei ist leer.')
    if len(content) > MAX_FILE_BYTES:
        raise ValueError('Eine Datei darf höchstens 5 MB groß sein.')
    truncated = False
    limit = MAX_WIZARD_TEXT_CHARS if complete else MAX_TEXT_CHARS
    if suffix == '.pdf':
        from pypdf import PdfReader
        try:
            reader = PdfReader(BytesIO(content))
            if reader.is_encrypted:
                raise ValueError('Verschlüsselte PDFs bitte zuerst entsperren.')
            chunks = []
            missing = []
            for index, page in enumerate(reader.pages):
                if index >= (400 if complete else 40) or sum(map(len, chunks)) > limit:
                    truncated = True
                    break
                stream = page.get_contents()
                if stream and len(stream.get_data()) > MAX_EXPANDED_BYTES:
                    raise ValueError('Diese PDF-Seite ist zu komplex. Bitte einen Textexport verwenden.')
                page_number = index + 1
                page_text = page.extract_text() or ''
                caption = f'[Seite {page_number}]'
                if complete and not page_text.strip():
                    page_text = (scanned_pages or {}).get(page_number, '')
                    if not page_text.strip():
                        missing.append(page_number)
                    else:
                        caption = f'[Seite {page_number}, prüfpflichtige Bildtranskription]'
                chunks.append(f'\n{caption}\n{page_text}')
            text = ''.join(chunks)
            if complete and truncated:
                raise ValueError('Die vollständige Quelle überschreitet das Verarbeitungslimit. Bitte die Datei aufteilen.')
            if missing:
                raise PdfScanRequired(missing)
            if not any(chunk.split(']\n', 1)[-1].strip() for chunk in chunks):
                raise ValueError('Das PDF enthält keinen auslesbaren Text. Für Scans bitte zuerst OCR oder einen Textexport verwenden.')
        except ValueError:
            raise
        except Exception as exc:
            raise ValueError('Das PDF konnte nicht gelesen werden.') from exc
    elif suffix == '.docx':
        try:
            with ZipFile(BytesIO(content)) as archive:
                info = archive.getinfo('word/document.xml')
                if info.file_size > MAX_EXPANDED_BYTES:
                    raise ValueError('Das entpackte Word-Dokument ist zu groß.')
                xml = archive.read(info)
                if b'<!DOCTYPE' in xml or b'<!ENTITY' in xml:
                    raise ValueError('Das Word-Dokument enthält nicht unterstützte XML-Deklarationen.')
                root = ElementTree.fromstring(xml)
            ns = {'w': 'http://schemas.openxmlformats.org/wordprocessingml/2006/main'}
            text = '\n'.join(''.join(p.itertext()) for p in root.findall('.//w:p', ns))
        except (BadZipFile, KeyError, ElementTree.ParseError) as exc:
            raise ValueError('Das Word-Dokument konnte nicht gelesen werden.') from exc
    elif complete and suffix == '.pptx':
        try:
            with ZipFile(BytesIO(content)) as archive:
                slides = sorted(
                    (item for item in archive.infolist()
                     if re.fullmatch(r'ppt/slides/slide[1-9][0-9]*\.xml', item.filename)),
                    key=lambda item: int(re.search(r'([0-9]+)\.xml$', item.filename)[1]),
                )
                if len(slides) > 400 or sum(item.file_size for item in slides) > MAX_EXPANDED_BYTES:
                    raise ValueError('Die Präsentation überschreitet das Verarbeitungslimit.')
                chunks = []
                for item in slides:
                    xml = archive.read(item)
                    if b'<!DOCTYPE' in xml or b'<!ENTITY' in xml:
                        raise ValueError('Die Präsentation enthält nicht unterstützte XML-Deklarationen.')
                    root = ElementTree.fromstring(xml)
                    namespace = '{http://schemas.openxmlformats.org/drawingml/2006/main}'
                    lines = [''.join(node.text or '' for node in paragraph.iter(namespace + 't'))
                             for paragraph in root.iter(namespace + 'p')]
                    number = re.search(r'([0-9]+)\.xml$', item.filename)[1]
                    if not any(line.strip() for line in lines):
                        raise ValueError(f'Folie {number} enthält keinen auslesbaren Text. Bitte als Bild hochladen.')
                    chunks.append(f'[Folien-ID {number}]\n' + '\n'.join(lines))
                text = '\n\n'.join(chunks)
        except (BadZipFile, ElementTree.ParseError) as exc:
            raise ValueError('Die Präsentation konnte nicht gelesen werden.') from exc
    elif suffix in TEXT_EXTENSIONS or (complete and suffix == '.svg'):
        try:
            text = content.decode('utf-16' if content.startswith((b'\xff\xfe', b'\xfe\xff')) else 'utf-8-sig')
        except UnicodeDecodeError:
            text = content.decode('cp1252', errors='replace')
        if any(ord(char) < 32 and char not in '\n\r\t' for char in text):
            raise ValueError('Die Datei enthält Binärdaten. Bitte einen Textexport verwenden.')
    else:
        raise ValueError('Unterstützt werden PDF mit Text, DOCX und Textdateien (auch DBC, ARXML und LDF).')
    text = text.strip()
    if not text:
        raise ValueError('Die Datei enthält keinen auslesbaren Text.')
    if complete and (truncated or len(text) > limit):
        raise ValueError('Die vollständige Quelle überschreitet das Verarbeitungslimit. Bitte die Datei aufteilen.')
    return {'name': name, 'size': len(content), 'format': suffix[1:].upper(),
            'text': text[:limit], 'truncated': truncated or len(text) > limit,
            **({'original_sha256': sha256(content).hexdigest()} if complete else {})}
