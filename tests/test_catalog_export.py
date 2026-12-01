"""The catalog export: every vendor once, with the public fields a catalog page shows."""

from __future__ import annotations

from types import SimpleNamespace

from scripts.catalog_export import export, vendor_record
from web_router.vendors.catalog import builtin_catalog


def test_export_lists_every_vendor_once_with_public_fields():
    data = export(builtin_catalog())
    slugs = [vendor["slug"] for vendor in data["vendors"]]
    assert len(slugs) == len(set(slugs)) == data["vendor_count"]
    assert sum(category["vendor_count"] for category in data["categories"]) == data["vendor_count"]
    fmp = next(vendor for vendor in data["vendors"] if vendor["slug"] == "fmp")
    assert fmp["env_vars"] == "FMP_API_KEY"
    assert 'call_data_api("fmp.' in fmp["code_sample"]


def test_record_hash_changes_with_its_fields():
    vendor = builtin_catalog().all()[0]
    record = vendor_record(vendor)
    assert vendor_record(vendor)["hash"] == record["hash"]
    edited = vendor.model_copy(update={"summary": vendor.summary + " Edited."})
    assert vendor_record(edited)["hash"] != record["hash"]


def test_oauth_label_follows_the_grant():
    vendors = {vendor["slug"]: vendor for vendor in export(builtin_catalog())["vendors"]}
    assert vendors["finra"]["auth"] == "OAuth client credentials"


def test_sample_uses_documented_examples_when_no_input_is_required():
    adyntel = next(vendor for vendor in export(builtin_catalog())["vendors"] if vendor["slug"] == "adyntel")
    assert "'company_domain': 'nike.com'" in adyntel["code_sample"]


def test_samples_are_python_that_runs():
    """Python literals, not JSON: a sample with a boolean example must still run once pasted."""

    class Router:
        def call_data_api(self, endpoint, params=None):
            return SimpleNamespace(data=None)

    for vendor in export(builtin_catalog())["vendors"]:
        if vendor["code_sample"]:
            code = vendor["code_sample"].replace("router = WebRouter()", "router = Router()")
            exec(code.replace("from web_router import WebRouter\n", ""), {"Router": Router})
    dropleads = next(vendor for vendor in export(builtin_catalog())["vendors"] if vendor["slug"] == "dropleads")
    assert "True" in dropleads["code_sample"] and "true" not in dropleads["code_sample"]
