"""Automated verification tests for the Medallion Data Warehouse repository."""

import json
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def test_source_datasets_present():
    required = [
        ROOT / "datasets/source_crm/cust_info.csv",
        ROOT / "datasets/source_crm/prd_info.csv",
        ROOT / "datasets/source_crm/sales_details.csv",
        ROOT / "datasets/source_erp/cust_az12.csv",
        ROOT / "datasets/source_erp/loc_a101.csv",
        ROOT / "datasets/source_erp/px_cat_g1v2.csv",
    ]
    for path in required:
        assert path.exists(), f"Missing dataset: {path}"
        assert path.stat().st_size > 100


def test_drawio_diagrams_valid_xml():
    for diagram in ["medallion_architecture.drawio", "star_schema_erd.drawio"]:
        path = ROOT / "docs/diagrams" / diagram
        assert path.exists()
        tree = ET.parse(path)
        assert tree.getroot().tag == "mxfile"


def test_etl_execution_summary_and_zero_qa_failures():
    summary_path = ROOT / "reports/etl_execution_summary.json"
    assert summary_path.exists(), "Run `python run_pipeline.py` first to populate ETL summary"
    summary = json.loads(summary_path.read_text(encoding="utf-8"))

    assert len(summary["qa_silver"]) == 9
    assert len(summary["qa_gold"]) == 5
    for check in summary["qa_silver"] + summary["qa_gold"]:
        assert check["fail_count"] == 0, f"QA check failed: {check}"

    assert summary["row_counts"]["gold.fact_sales"] == 60398
    assert summary["row_counts"]["gold.dim_customers"] == 18484
    assert summary["row_counts"]["gold.dim_products"] == 295
    assert summary["kpis"]["total_sales"] > 0


def test_powerbi_dashboard_and_charts_generated():
    assert (ROOT / "powerbi/executive_dashboard.html").exists()
    assert (ROOT / "powerbi/dax_measures.dax").exists()
    assert (ROOT / "reports/figures/executive_overview.png").exists()
    assert (ROOT / "reports/figures/category_and_cohort_mix.png").exists()
    assert (ROOT / "docs/diagrams/medallion_architecture.png").exists()
    assert (ROOT / "docs/diagrams/star_schema_erd.png").exists()
