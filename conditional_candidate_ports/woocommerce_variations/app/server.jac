"""Available-variation array projection with post-filter bulk image loading."""
node VariableProduct { has key: str, parent_image: str; }
node Variation {
    has key: str, position: int, sku: str, published: bool, in_stock: bool,
        price_cents: int, own_image: str, gallery_ids: list[str];
}
node Attachment { has key: str, url: str, alt_text: str; }
edge ProductVariation {}
edge VariationImage {}
edge SuiteEntry {}

walker AvailableVariations {
    has hide_out_of_stock: bool, hide_invisible: bool;
    can read with VariableProduct entry {
        variants = [->:ProductVariation:->[?:Variation]];
        variants.sort(key=lambda (v: Variation) { v.position; });
        kept: list[Variation] = [];
        for variant in variants {
            if self.hide_out_of_stock and not variant.in_stock { continue; }
            if self.hide_invisible and (not variant.published or variant.price_cents < 0) {
                continue;
            }
            kept.append(variant);
        }
        images: dict[str, Attachment] = {};
        if kept {
            # One batch for the surviving variations, including shared media.
            attachments = [kept ->:VariationImage:->[?:Attachment]];
            for image in attachments { images[image.key] = image; }
        }
        rows: list[dict] = [];
        for variant in kept {
            selected = variant.own_image;
            if not selected and variant.gallery_ids { selected = variant.gallery_ids[0]; }
            if not selected { selected = here.parent_image; }
            photo = images[selected];
            gallery: list[str] = [];
            for image_id in variant.gallery_ids { gallery.append(images[image_id].url); }
            rows.append({"key": variant.key, "sku": variant.sku, "in_stock": variant.in_stock,
                "price_cents": variant.price_cents, "image_id": photo.key, "url": photo.url,
                "alt": photo.alt_text, "gallery": gallery});
        }
        report {"rows": rows};
    }
}
