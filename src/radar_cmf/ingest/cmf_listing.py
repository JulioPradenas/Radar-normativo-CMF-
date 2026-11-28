import re
from datetime import date, datetime
from urllib.parse import urljoin

from bs4 import BeautifulSoup, Tag

from radar_cmf.config import CMF_LISTING_URL
from radar_cmf.models import NormaRecord, Relation, RelationType

N_COLUMNS = 18
# Column index of the "número" cell of each relation; the next column holds its dates.
RELATION_COLUMNS: dict[int, RelationType] = {
    9: RelationType.MODIFICA,
    11: RelationType.MODIFICADA_POR,
    13: RelationType.DEROGA,
    15: RelationType.DEROGADA_POR,
}
VIGENCIA_COLUMN = 17

PDF_STEM_RE = re.compile(r"/([a-z]+_\d+_\d{4})\.pdf$", re.IGNORECASE)
DATE_RE = re.compile(r"\d{2}/\d{2}/\d{4}")


def _parse_date(text: str) -> date:
    return datetime.strptime(text, "%d/%m/%Y").date()


def _pdf_stems(cell: Tag) -> list[str]:
    stems = []
    for anchor in cell.find_all("a", href=True):
        match = PDF_STEM_RE.search(anchor["href"].strip())
        if match:
            stems.append(match.group(1).lower())
    return stems


def _parse_row(cells: list[Tag]) -> NormaRecord:
    tipo = cells[0].get_text(strip=True)
    numero = int(re.sub(r"\D", "", cells[1].get_text(strip=True)))
    fecha = _parse_date(DATE_RE.search(cells[2].get_text()).group())

    pdf_anchor = next((a for a in cells[1].find_all("a", href=True) if PDF_STEM_RE.search(a["href"].strip())), None)
    if pdf_anchor is not None:
        norma_id = PDF_STEM_RE.search(pdf_anchor["href"].strip()).group(1).lower()
        pdf_url = urljoin(CMF_LISTING_URL, pdf_anchor["href"].strip())
    else:
        norma_id = f"{tipo.lower()}_{numero}_{fecha.year}"
        pdf_url = None

    relations = []
    for column, relation_type in RELATION_COLUMNS.items():
        targets = _pdf_stems(cells[column])
        dates = [_parse_date(d) for d in DATE_RE.findall(cells[column + 1].get_text())]
        for position, target_id in enumerate(targets):
            relations.append(
                Relation(
                    source_id=norma_id,
                    target_id=target_id,
                    relation_type=relation_type,
                    target_fecha=dates[position] if position < len(dates) else None,
                )
            )

    vigencia_text = re.sub(r"\W", "", cells[VIGENCIA_COLUMN].get_text()).lower()
    return NormaRecord(
        norma_id=norma_id,
        tipo=tipo,
        numero=numero,
        fecha=fecha,
        titulo=" ".join(cells[3].get_text().split()),
        pdf_url=pdf_url,
        vigente_fuente="novigente" not in vigencia_text,
        relations=relations,
    )


def parse_listing(html: str) -> list[NormaRecord]:
    soup = BeautifulSoup(html, "lxml")
    records = []
    for row in soup.find_all("tr"):
        cells = row.find_all("td", recursive=False)
        if len(cells) != N_COLUMNS:
            continue
        records.append(_parse_row(cells))
    return records
