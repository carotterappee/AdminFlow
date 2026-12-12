import math
import threading
import pytesseract
import pypdfium2 as pdfium

from io import BytesIO
from pathlib import Path
from PIL import Image, ImageOps
from pypdf import PdfReader


PDF_LOCK = threading.Lock()

MAX_PAGES = 20
MAX_OCR_PAGES = 5
MAX_IMAGE_PIXELS = 25000000


def preparer_image(image):

    if image.width * image.height > MAX_IMAGE_PIXELS:
        raise ValueError("Image trop volumineuse.")

    image = ImageOps.exif_transpose(image)

    image = image.convert("L")

    image.thumbnail((3000, 3000))

    image = ImageOps.autocontrast(image)

    return image


def lire_image(image):

    image = preparer_image(image)

    return pytesseract.image_to_string(
        image,
        lang="fra+eng",
        config="--oem 3 --psm 3",
        timeout=20
    ).strip()


def convertir_page(contenu, numero):

    with PDF_LOCK:

        document = pdfium.PdfDocument(contenu)

        try:

            page = document[numero]

            try:

                largeur, hauteur = page.get_size()

                if largeur <= 0 or hauteur <= 0:
                    raise ValueError("Dimensions PDF invalides.")

                scale = min(
                    300 / 72,
                    3000 / max(largeur, hauteur)
                )

                bitmap = page.render(scale=scale)

                try:
                    return bitmap.to_pil().copy()
                finally:
                    bitmap.close()

            finally:
                page.close()

        finally:
            document.close()


def extraire_document(nom, contenu, forcer_ocr=False):

    extension = Path(nom).suffix.lower()

    if extension in [".jpg", ".jpeg", ".png"]:

        with Image.open(BytesIO(contenu)) as image:

            if image.format not in ["JPEG", "PNG"]:
                raise ValueError("Format image non reconnu.")

            texte = lire_image(image)

        return texte, "OCR photo"

    if extension != ".pdf":
        raise ValueError("Format non pris en charge.")

    reader = PdfReader(BytesIO(contenu))

    if reader.is_encrypted:
        raise ValueError("PDF protégé par mot de passe.")

    if len(reader.pages) > MAX_PAGES:
        raise ValueError("Limite de 20 pages par PDF.")

    textes = []
    pages_ocr = 0
    pages_numeriques = 0
    pages_vides = 0

    for numero, page in enumerate(reader.pages):

        try:
            texte_natif = page.extract_text() or ""
        except Exception:
            texte_natif = ""

        caracteres = sum(
            c.isalnum() for c in texte_natif
        )

        if caracteres >= 60 and not forcer_ocr:

            texte = texte_natif
            pages_numeriques += 1

        else:

            if pages_ocr >= MAX_OCR_PAGES:
                raise ValueError(
                    "Limite de 5 pages OCR par PDF."
                )

            image = convertir_page(contenu, numero)

            try:
                texte = lire_image(image)
            finally:
                image.close()

            pages_ocr += 1

        if not texte.strip():
            pages_vides += 1

        textes.append(texte)

    if pages_ocr and pages_numeriques:
        methode = "PDF mixte + OCR"

    elif pages_ocr:
        methode = "OCR scan"

    else:
        methode = "PDF numérique"

    if pages_vides:
        methode += f" - {pages_vides} page(s) sans texte"

    return "\n".join(textes), methode
