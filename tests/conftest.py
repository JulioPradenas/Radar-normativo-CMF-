from pathlib import Path

import pytest
from fpdf import FPDF

LEGAL_PARAGRAPH = (
    "La Comisión para el Mercado Financiero, en uso de las facultades que le confiere la ley, "
    "establece las siguientes obligaciones de información para las entidades fiscalizadas, "
    "las que deberán ser remitidas en los plazos y formatos que se indican a continuación. "
)


@pytest.fixture
def text_pdf(tmp_path: Path) -> Path:
    pdf = FPDF()
    for heading in ("Artículo 1", "Artículo 2", "Artículo 3"):
        pdf.add_page()
        pdf.set_font("Helvetica", size=11)
        pdf.multi_cell(0, 6, f"{heading}.- {LEGAL_PARAGRAPH * 2}")
    path = tmp_path / "text.pdf"
    pdf.output(str(path))
    return path


@pytest.fixture
def blank_pdf(tmp_path: Path) -> Path:
    pdf = FPDF()
    pdf.add_page()
    pdf.add_page()
    path = tmp_path / "blank.pdf"
    pdf.output(str(path))
    return path


@pytest.fixture
def scanned_pdf(tmp_path: Path) -> Path:
    from PIL import Image, ImageDraw, ImageFont

    image = Image.new("RGB", (1200, 300), "white")
    draw = ImageDraw.Draw(image)
    draw.text((40, 100), "ARTICULO PRIMERO NORMA GENERAL", fill="black", font=ImageFont.load_default(size=56))
    image_path = tmp_path / "scan.png"
    image.save(image_path)
    pdf = FPDF()
    pdf.add_page()
    pdf.image(str(image_path), x=5, y=20, w=200)
    path = tmp_path / "scanned.pdf"
    pdf.output(str(path))
    return path
