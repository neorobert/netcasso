"""Vendor shown for nodes drawn with neutral icons: the main vendor once in the subtitle, a label
prefix for the others, nothing for a vendor whose icons are installed."""
import copy

from netcasso.engine import iconlib


def spec(*nodes, subtitle=None):
    meta = {"title": "t", **({"subtitle": subtitle} if subtitle else {})}
    return {"netcasso": 1, "meta": meta,
            "nodes": [{"id": f"n{i}", "type": t, "label": label, **({"vendor": v} if v else {})}
                      for i, (t, label, v) in enumerate(nodes)]}


def labels(s):
    return [n["label"] for n in s["nodes"]]


def test_single_vendor_in_the_subtitle_and_no_prefix():
    s = iconlib.apply_vendor_labels(spec(("switch-l3", "CORE-1", "cisco"), ("switch-l2", "ACC-1", "cisco")))
    assert s["meta"]["subtitle"] == "Vendor: Cisco"
    assert labels(s) == ["CORE-1", "ACC-1"]


def test_main_vendor_in_the_subtitle_others_prefixed():
    s = iconlib.apply_vendor_labels(spec(("switch-l3", "CORE-1", "cisco"), ("switch-l2", "ACC-1", "cisco"),
                                         ("router", "AGG-1", "huawei"), ("server", "SRV1", None),
                                         subtitle="Campus"))
    assert s["meta"]["subtitle"] == "Campus · Vendor: Cisco unless labelled"
    assert labels(s) == ["CORE-1", "ACC-1", "Huawei AGG-1", "SRV1"]


def test_subtitle_that_already_names_the_vendor_is_kept():
    s = iconlib.apply_vendor_labels(spec(("firewall", "FW-A", "fortinet"), subtitle="FORTINET HA cluster"))
    assert s["meta"]["subtitle"] == "FORTINET HA cluster"
    s = iconlib.apply_vendor_labels(spec(("firewall", "FW-A", "palo-alto"), subtitle="Palo Alto pair"))
    assert s["meta"]["subtitle"] == "Palo Alto pair"


def test_vendor_inside_a_word_does_not_count():
    s = iconlib.apply_vendor_labels(spec(("switch-l2", "SW1", "cisco"), subtitle="Ciscoish lab"))
    assert s["meta"]["subtitle"] == "Ciscoish lab · Vendor: Cisco"


def test_tie_goes_to_the_alphabetically_first_vendor():
    s = iconlib.apply_vendor_labels(spec(("firewall", "EDGE-A", "fortinet"), ("switch-l2", "SW1", "cisco")))
    assert s["meta"]["subtitle"] == "Vendor: Cisco unless labelled"
    assert labels(s) == ["Forti EDGE-A", "SW1"]


def test_no_vendor_leaves_the_spec_alone():
    s = spec(("router", "R1", None))
    assert iconlib.apply_vendor_labels(copy.deepcopy(s)) == s


def test_idempotent():
    once = iconlib.apply_vendor_labels(spec(("switch-l3", "CORE-1", "cisco"), ("router", "AGG-1", "huawei"),
                                            subtitle="Campus"))
    assert iconlib.apply_vendor_labels(copy.deepcopy(once)) == once


def test_installed_vendor_icons_are_not_mentioned(monkeypatch):
    """With a pack for cisco installed (simulated: the netcasso set stands in for it), cisco is
    neither in the subtitle nor in a prefix; huawei, still neutral, becomes the main vendor."""
    monkeypatch.setitem(iconlib.VENDORS, "cisco", {**iconlib.VENDORS["cisco"], "sets": ["netcasso"]})
    s = iconlib.apply_vendor_labels(spec(("switch-l3", "CORE-1", "cisco"), ("switch-l2", "ACC-1", "cisco"),
                                         ("router", "AGG-1", "huawei")))
    assert s["meta"]["subtitle"] == "Vendor: Huawei"
    assert labels(s) == ["CORE-1", "ACC-1", "AGG-1"]


def test_only_installed_vendors_give_no_subtitle(monkeypatch):
    monkeypatch.setitem(iconlib.VENDORS, "cisco", {**iconlib.VENDORS["cisco"], "sets": ["netcasso"]})
    s = iconlib.apply_vendor_labels(spec(("switch-l3", "CORE-1", "cisco")))
    assert "subtitle" not in s["meta"] and labels(s) == ["CORE-1"]


def test_vendor_name():
    assert [iconlib.vendor_name(v) for v in ("cisco", "palo-alto", "hpe", "check point")] == \
        ["Cisco", "Palo Alto", "HPE", "Check Point"]
