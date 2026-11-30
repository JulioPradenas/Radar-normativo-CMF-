import pandas as pd

from radar_cmf.load.bigquery_loader import obligaciones_to_frame
from radar_cmf.models import Obligacion


def test_obligaciones_frame_ids_are_unique():
    items = [
        Obligacion(norma_id="ley_21521", section_label="Artículo 12", sujeto="inscritos", deber="políticas"),
        Obligacion(
            norma_id="ley_21521",
            section_label="Artículo 19 (parte 2)",
            sujeto="Comisión",
            deber="pronunciarse",
            plazo="seis meses",
        ),
    ]
    frame = obligaciones_to_frame(items)
    assert list(frame.columns) == ["obligacion_id", "norma_id", "section_label", "sujeto", "deber", "plazo"]
    assert frame["obligacion_id"].is_unique
    assert len(frame) == 2
    pd.testing.assert_frame_equal(obligaciones_to_frame(items), obligaciones_to_frame(items))
