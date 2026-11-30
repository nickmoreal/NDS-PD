from dataclasses import dataclass, field, asdict
from typing import List, Optional, Dict, Any


@dataclass
class ProductVariant:
    sku: Optional[str] = None
    rms_sku_id: Optional[str] = None
    upc: Optional[str] = None
    gtin: Optional[str] = None
    color_id: Optional[str] = None
    color_name: Optional[str] = None
    color_swatch_url: Optional[str] = None
    size_id: Optional[str] = None
    size_name: Optional[str] = None
    width_name: Optional[str] = None
    current_price: Optional[float] = None
    original_price: Optional[float] = None
    currency: Optional[str] = "USD"
    is_on_sale: bool = False
    in_stock: bool = True
    inventory_count: Optional[int] = None
    image_url: Optional[str] = None
    extra_attributes: Dict[str, Any] = field(default_factory=dict)


@dataclass
class ProductDetail:
    url: str
    product_id: Optional[str] = None
    style_id: Optional[str] = None
    title: Optional[str] = None
    brand: Optional[str] = None
    category: Optional[str] = None
    description: Optional[str] = None
    details_and_care: List[str] = field(default_factory=list)
    current_price: Optional[float] = None
    original_price: Optional[float] = None
    price_range: Optional[str] = None
    currency: str = "USD"
    is_on_sale: bool = False
    in_stock: bool = True
    rating: Optional[float] = None
    review_count: Optional[int] = None
    all_colors: List[str] = field(default_factory=list)
    all_sizes: List[str] = field(default_factory=list)
    images: List[str] = field(default_factory=list)
    primary_image: Optional[str] = None
    variants: List[ProductVariant] = field(default_factory=list)
    raw_metadata: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    def to_flat_rows(self) -> List[Dict[str, Any]]:
        """
        Flatten product and its variants into individual rows suitable for CSV/Excel export.
        If no variants exist, returns a single row with product-level details.
        """
        base_data = {
            "Product ID": self.product_id or self.style_id or "",
            "Title": self.title or "",
            "Brand": self.brand or "",
            "Category": self.category or "",
            "Overall In Stock": "Yes" if self.in_stock else "No",
            "Rating": self.rating or "",
            "Review Count": self.review_count or "",
            "Product URL": self.url,
            "Primary Image": self.primary_image or (self.images[0] if self.images else ""),
            "Description": self.description or "",
            "Details & Care": " | ".join(self.details_and_care),
        }

        if not self.variants:
            row = dict(base_data)
            row.update({
                "SKU": "",
                "UPC / GTIN": "",
                "Color": ", ".join(self.all_colors),
                "Size": ", ".join(self.all_sizes),
                "Variant Current Price": self.current_price or "",
                "Variant Original Price": self.original_price or "",
                "Currency": self.currency,
                "Variant In Stock": "Yes" if self.in_stock else "No",
                "Variant Image": self.primary_image or "",
            })
            return [row]

        rows = []
        for v in self.variants:
            row = dict(base_data)
            # Format UPC/GTIN so Excel does not convert large numbers to scientific notation
            raw_upc = v.upc or v.gtin or ""
            formatted_upc = f'="{raw_upc}"' if raw_upc and raw_upc.isdigit() and len(raw_upc) > 8 else raw_upc

            row.update({
                "SKU": v.sku or v.rms_sku_id or "",
                "UPC / GTIN": formatted_upc,
                "Color": v.color_name or "",
                "Size": v.size_name or "",
                "Variant Current Price": v.current_price if v.current_price is not None else self.current_price or "",
                "Variant Original Price": v.original_price if v.original_price is not None else self.original_price or "",
                "Currency": v.currency or self.currency,
                "Variant In Stock": "Yes" if v.in_stock else "No",
                "Variant Image": v.image_url or self.primary_image or "",
            })
            rows.append(row)
        return rows
