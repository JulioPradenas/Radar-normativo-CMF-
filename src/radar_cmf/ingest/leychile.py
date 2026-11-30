import re

from lxml import etree

from radar_cmf.ingest.cmf_listing import get_with_retries
from radar_cmf.models import Chunk
from radar_cmf.parse.chunker import ARTICLE_RE, article_label, split_section

# www.leychile.cl/Consulta/obtxml now answers 401 (API key); the same XML is still served without key by www.bcn.cl.
LEYCHILE_XML_URL = "https://www.bcn.cl/leychile/consulta/obtxml?opt=7&idNorma={id_norma}"
LEY_NAMESPACE = {"l": "http://www.leychile.cl/esquemas"}


def fetch_ley_xml(id_norma: int) -> str:
    response = get_with_retries(LEYCHILE_XML_URL.format(id_norma=id_norma))
    return response.content.decode("utf-8", errors="replace")


def _clean(text: str) -> str:
    lines = [" ".join(line.split()) for line in text.splitlines()]
    return re.sub(r"\n{2,}", "\n", "\n".join(line for line in lines if line)).strip()


def parse_ley_xml(xml: str, norma_id: str) -> list[Chunk]:
    """One chunk per article (long ones split into parts); the article label comes from its own heading text."""
    root = etree.fromstring(xml.encode("utf-8"))
    chunks: list[Chunk] = []
    for part in root.iterfind(".//l:EstructuraFuncional[@tipoParte='Artículo']", LEY_NAMESPACE):
        text_element = part.find("l:Texto", LEY_NAMESPACE)
        text = _clean(text_element.text or "") if text_element is not None else ""
        if not text:
            continue
        heading = ARTICLE_RE.match(text)
        label = article_label(heading.group(1), heading.group(2)) if heading else f"Artículo (id {part.get('idParte')})"
        for piece_label, _, piece in split_section(label, text):
            ordinal = len(chunks) + 1
            chunk_id = f"{norma_id}#{ordinal:03d}"
            chunks.append(Chunk(chunk_id=chunk_id, norma_id=norma_id, section_label=piece_label, ordinal=ordinal, page_start=1, text=piece))
    return chunks
