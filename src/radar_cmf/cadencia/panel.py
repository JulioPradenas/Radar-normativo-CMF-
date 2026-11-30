from collections import Counter
from datetime import date

from pydantic import BaseModel

from radar_cmf.models import NormaRecord

_MESES = {
    1: "enero",
    2: "febrero",
    3: "marzo",
    4: "abril",
    5: "mayo",
    6: "junio",
    7: "julio",
    8: "agosto",
    9: "septiembre",
    10: "octubre",
    11: "noviembre",
    12: "diciembre",
}


class PeakMonth(BaseModel):
    year: int
    month: int
    count: int

    @property
    def label(self) -> str:
        return f"{_MESES[self.month]} {self.year}"


class CadenceReport(BaseModel):
    snapshot_date: date
    total: int
    by_year: dict[int, int]
    peak: PeakMonth | None
    window_start: int
    window_mean: float | None


def cadence_from_records(
    records: list[NormaRecord],
    snapshot_date: date,
    window_start: int = 2019,
) -> CadenceReport:
    ncg = [record for record in records if record.tipo == "NCG"]
    by_year = dict(sorted(Counter(record.fecha.year for record in ncg).items()))
    by_month = Counter((record.fecha.year, record.fecha.month) for record in ncg)
    peak = None
    if by_month:
        (year, month), count = max(by_month.items(), key=lambda item: (item[1], item[0]))
        peak = PeakMonth(year=year, month=month, count=count)
    window = [by_year[year] for year in by_year if year >= window_start]
    mean = (sum(window) / len(window)) if window else None
    return CadenceReport(
        snapshot_date=snapshot_date,
        total=len(ncg),
        by_year=by_year,
        peak=peak,
        window_start=window_start,
        window_mean=mean,
    )


def format_cadencia_markdown(report: CadenceReport) -> str:
    lines = [
        f"# Cadencia histórica NCG (snapshot {report.snapshot_date.isoformat()})",
        "",
        f"{report.total} NCG en la tabla CMF.",
        "",
    ]
    if report.peak:
        lines += [
            f"Mes pico: **{report.peak.label}** con **{report.peak.count}** NCG "
            f"(el gancho de «6 NCG en un mes» queda por debajo del máximo observado).",
            "",
        ]
    if report.window_mean is not None:
        lines += [
            f"Media anual desde {report.window_start}: **{report.window_mean:.1f}** NCG/año.",
            "",
        ]
    lines += ["## NCG por año", "", "| Año | NCG |", "|---|---|"]
    lines += [f"| {year} | {count} |" for year, count in report.by_year.items()]
    recent = [(year, count) for year, count in report.by_year.items() if year >= report.window_start]
    if recent:
        lines += ["", "```mermaid", "xychart-beta", '    title "NCG por año"', "    x-axis [" + ", ".join(str(y) for y, _ in recent) + "]"]
        lines.append("    y-axis \"NCG\"")
        lines.append("    bar [" + ", ".join(str(c) for _, c in recent) + "]")
        lines.append("```")
        lines.append("")
    return "\n".join(lines)
