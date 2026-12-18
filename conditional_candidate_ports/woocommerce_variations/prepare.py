"""Native suite adapter, constructed graph and reference for woocommerce_variations."""
import sys
from ..common import Candidate, Graph, SIZES, op, project, tree_tables

APP = "woocommerce_variations"
NODES = ("VariableProduct", "Variation", "Attachment")
EDGES = ("ProductVariation", "VariationImage")
HELPERS = ()
TYPES = {"SuiteEntry": ("Root", "VariableProduct"),
         "ProductVariation": ("VariableProduct", "Variation"),
         "VariationImage": ("Variation", "Attachment")}


def operations(scale):
    return [op(name, target, "AvailableVariations",
               hide_out_of_stock=hide_stock, hide_invisible=hide_hidden)
            for name, target, hide_stock, hide_hidden in [
                ("stock_only", "item", True, True),
                ("include_out_of_stock", "item", False, True),
                ("unfiltered", "item", False, False),
                ("sold_out", "other", True, True)]]


def make_fixture(scale="moderate", seed=42):
    count = (16, 128, 512)[SIZES.index(scale)]
    g = Graph()
    def media(key):
        if key not in g.nodes:
            g.node(key, "Attachment", url=f"/media/{key}.jpg", alt_text=f"Photo {key}")
        return key

    for product, size in (("item", count), ("other", 4)):
        fallback = media(product + "-parent")
        g.node(product, "VariableProduct", parent_image=fallback)
        g.edge("@actor", "SuiteEntry", product)
        for i in range(size):
            key = f"{product}-{i}"
            featured = media(key + "-own") if i % 3 == 0 else ""
            gallery = ([media(key + "-detail"), media(product + "-shared")] if i % 3 != 2 else [])
            g.node(key, "Variation", position=i, sku=f"SKU-{key}", published=i % 7 != 5,
                   in_stock=product == "item" and i % 5 == 0,
                   price_cents=-1 if i % 11 == 6 else 1000 + i,
                   own_image=featured, gallery_ids=gallery)
            g.edge(product, "ProductVariation", key)
            # The effective featured ID inherits the parent when unset.
            for image in dict.fromkeys([featured or fallback, *gallery]):
                g.edge(key, "VariationImage", image)
    return g.finish(APP, scale, seed, item_variants=count, missing_price_cents=-1)


def validate_fixture(f):
    rows, out = project(f, TYPES)
    variations = set()
    for product in out["@actor", "SuiteEntry"]:
        variants = out[product, "ProductVariation"]
        assert len(variants) == len({rows[k]["position"] for k in variants})
        for key in variants:
            assert key not in variations
            variations.add(key)
            v = rows[key]
            featured = v["own_image"] or rows[product]["parent_image"]
            assert set(out[key, "VariationImage"]) == {featured, *v["gallery_ids"]}
    return dict(variants=len(variations), attachments=sum(n["type"] == "Attachment" for n in f["nodes"]))


def reference(f, operation):
    rows, out = project(f, TYPES)
    b, product = operation["body"], operation["target_key"]
    variants = [rows[k] for k in out[product, "ProductVariation"]]
    if b["hide_invisible"]:
        variants = [v for v in variants if v["published"] and v["price_cents"] != -1]
    if b["hide_out_of_stock"]:
        variants = [v for v in variants if v["in_stock"]]
    def display(v):
        ordered = [v["own_image"], *v["gallery_ids"], rows[product]["parent_image"]]
        image = rows[next(k for k in ordered if k)]
        return dict(key=v["key"], sku=v["sku"], price_cents=v["price_cents"],
                    in_stock=v["in_stock"], image_id=image["key"], url=image["url"],
                    alt=image["alt_text"], gallery=[rows[k]["url"] for k in v["gallery_ids"]])
    return {"rows": [display(v) for v in sorted(variants, key=lambda v: v["position"])]}


def adapter(app=APP, scale="moderate", seed=42):
    return Candidate(sys.modules[__name__], app, scale, seed)


def prepare_case(app, scale, seed, directory):
    return adapter(app, scale, seed).prepare_case(app, scale, seed, directory)
