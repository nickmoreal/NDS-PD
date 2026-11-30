import json
import re
from typing import Optional, Dict, Any, List
from bs4 import BeautifulSoup
from models import ProductDetail, ProductVariant


class CatalogParser:
    """
    Multi-strategy parser for Retail Product Detail Pages (PDP).
    Extracts complete product specifications, pricing, stock levels,
    UPC/GTIN barcodes, and all size/color variants from:
    1. Modern productDisplay schema (coreProducts, coreChoices, items, upcs)
    2. Legacy viewData / styles schema
    3. Next.js / hydrated state
    4. Schema.org JSON-LD
    5. HTML DOM fallback
    """

    BOT_CHALLENGE_KEYWORDS = [
        "unusual activity",
        "access denied",
        "robot check",
        "attention required",
        "verify you are human",
        "just a moment",
        "blocked"
    ]

    def _is_valid_product(self, product: Optional[ProductDetail]) -> bool:
        if not product:
            return False
        if not product.title:
            return False
        title_lower = product.title.lower()
        if any(kw in title_lower for kw in self.BOT_CHALLENGE_KEYWORDS):
            return False
        return True

    def parse(self, html_content: str, url: str) -> Optional[ProductDetail]:
        if any(kw in html_content[:2000].lower() for kw in ["unusual activity", "access denied", "robot check"]):
            return None

        soup = BeautifulSoup(html_content, "html.parser")

        # 1. Try parsing from window.__INITIAL_CONFIG__ or hydrated state
        initial_config = self._extract_initial_config(soup, html_content)
        if initial_config:
            product = self._parse_from_initial_config(initial_config, url)
            if self._is_valid_product(product):
                self._enrich_with_json_ld(soup, product)
                return product

        # 2. Try parsing from __NEXT_DATA__ if present
        next_data = self._extract_next_data(soup)
        if next_data:
            product = self._parse_from_next_data(next_data, url)
            if self._is_valid_product(product):
                self._enrich_with_json_ld(soup, product)
                return product

        # 3. Try parsing from schema.org JSON-LD
        product_ld = self._parse_from_json_ld(soup, url)
        if self._is_valid_product(product_ld):
            self._enrich_with_dom(soup, product_ld)
            return product_ld

        # 4. Fallback to direct HTML DOM parsing
        dom_product = self._parse_from_dom(soup, url)
        if self._is_valid_product(dom_product):
            return dom_product

        return None

    def _extract_initial_config(self, soup: BeautifulSoup, raw_html: str) -> Optional[Dict[str, Any]]:
        # 1. Search script tags
        for s in soup.find_all("script"):
            text = s.string or s.text or ""
            if "window.__INITIAL_CONFIG__" in text:
                try:
                    start_idx = text.find("window.__INITIAL_CONFIG__ = ")
                    if start_idx != -1:
                        json_start = start_idx + len("window.__INITIAL_CONFIG__ = ")
                        decoder = json.JSONDecoder()
                        data, _ = decoder.raw_decode(text[json_start:])
                        return data
                except Exception:
                    pass

        # 2. Check script tags with specific IDs
        script_tag = soup.find("script", id=re.compile(r"__INITIAL_CONFIG__|initial-state|__STATE__", re.I))
        if script_tag and script_tag.string:
            try:
                return json.loads(script_tag.string)
            except Exception:
                pass

        # 3. Regex fallback
        match = re.search(r"window\.__INITIAL_CONFIG__\s*=\s*", raw_html)
        if match:
            try:
                sub = raw_html[match.end():]
                decoder = json.JSONDecoder()
                data, _ = decoder.raw_decode(sub)
                return data
            except Exception:
                pass

        return None

    def _extract_next_data(self, soup: BeautifulSoup) -> Optional[Dict[str, Any]]:
        tag = soup.find("script", id="__NEXT_DATA__")
        if tag and tag.string:
            try:
                return json.loads(tag.string)
            except Exception:
                pass
        return None

    def _parse_from_initial_config(self, config: Dict[str, Any], url: str) -> Optional[ProductDetail]:
        # A. Check modern productDisplay structure
        pdp_entities = config.get("productDisplay", {}).get("productDisplaysById", {}).get("entities", {})
        if pdp_entities:
            # Pick first entity
            entity_id, entity = next(iter(pdp_entities.items()))
            return self._parse_from_pdp_entity(entity_id, entity, config, url)

        # B. Check legacy viewData / styles structure
        view_data = config.get("viewData", {}) or config.get("view", {}) or config
        product_node = (
            view_data.get("productDetails")
            or view_data.get("style")
            or view_data.get("product")
            or config.get("product")
            or {}
        )

        styles_map = view_data.get("styles") or config.get("styles") or {}
        if not product_node and isinstance(styles_map, dict) and styles_map:
            product_node = next(iter(styles_map.values()))

        if not product_node:
            product_node = self._find_deep_product_node(config)

        if not product_node:
            return None

        return self._parse_legacy_product_node(product_node, view_data, config, url)

    def _parse_from_pdp_entity(self, entity_id: str, entity: Dict[str, Any], full_config: Dict[str, Any], url: str) -> ProductDetail:
        """Parse modern productDisplay entity"""
        title = entity.get("copyProductTitle") or entity.get("productTitle") or entity.get("name")
        brand = entity.get("labelDisplayName") or entity.get("sellingBrand") or "Unknown"
        description = entity.get("copyDescription") or entity.get("description") or ""
        
        # Features / Details & Care
        details_list = []
        copy_features = entity.get("copyFeatures", [])
        if isinstance(copy_features, list):
            details_list.extend(copy_features)
        
        # Reviews / Rating
        reviews_node = full_config.get("reviews", {}).get("summaryByProductDisplayId", {}).get(str(entity_id), {})
        rating_val = None
        review_count = None
        if isinstance(reviews_node, dict):
            rating_val = self._to_float(reviews_node.get("averageRating") or reviews_node.get("rating"))
            review_count = int(reviews_node.get("totalReviewCount") or reviews_node.get("reviewCount") or 0)

        # Base prices
        propositions = entity.get("propositions", [])
        current_price = None
        original_price = None
        price_range = None
        currency = "USD"
        overall_in_stock = True

        if propositions and isinstance(propositions, list):
            prop = propositions[0]
            price_node = prop.get("sellingRetailPriceRange", {})
            min_p = self._to_float(price_node.get("min"))
            max_p = self._to_float(price_node.get("max"))
            current_price = min_p
            if min_p and max_p and min_p != max_p:
                price_range = f"${min_p:.2f} - ${max_p:.2f}"

            base_price_node = prop.get("baseRetailPriceRange", {})
            original_price = self._to_float(base_price_node.get("max") or base_price_node.get("min"))
            
            salability = prop.get("salability", {})
            if salability.get("status") in ("SOLD_OUT", "NOT_SELLABLE"):
                overall_in_stock = False

        # Parse Choices / Colors / Sizes / SKUs / UPCs / Images
        variants: List[ProductVariant] = []
        all_colors: List[str] = []
        all_sizes: List[str] = []
        images: List[str] = []

        core_products = entity.get("coreProducts", [])
        for cp in core_products:
            core_choices = cp.get("coreChoices", [])
            for choice in core_choices:
                color_name = choice.get("displayColorDescription") or choice.get("colorFamily", {}).get("label") or ""
                color_id = choice.get("coreChoiceId") or ""
                if color_name and color_name not in all_colors:
                    all_colors.append(color_name)

                # Collect shots/images for this color
                choice_images = []
                for shot in choice.get("orderedShots", []):
                    img_url = shot.get("imageUrl")
                    if img_url:
                        norm_img = self._normalize_url(img_url)
                        choice_images.append(norm_img)
                        if norm_img not in images:
                            images.append(norm_img)

                color_primary_img = choice_images[0] if choice_images else None

                # Items under this color choice
                items = choice.get("items", [])
                for it in items:
                    size_name = (
                        it.get("concatenatedDisplaySize")
                        or it.get("sizeDimension1", {}).get("label")
                        or it.get("sizeDimension1", {}).get("code")
                        or ""
                    )
                    if size_name and size_name not in all_sizes:
                        all_sizes.append(size_name)

                    # UPCs
                    upc_val = ""
                    for upc_obj in it.get("upcs", []):
                        if upc_obj.get("isPrimary") == "TRUE" or not upc_val:
                            upc_val = upc_obj.get("upc") or ""

                    # SKU
                    sku_obj = it.get("sku", {})
                    sku_id = sku_obj.get("skuId") or it.get("npin") or ""

                    # Variant Price & Stock
                    v_current_price = current_price
                    v_original_price = original_price
                    v_in_stock = True

                    sku_props = sku_obj.get("propositions", [])
                    if sku_props and isinstance(sku_props, list):
                        sp = sku_props[0]
                        # Stock
                        sal_status = sp.get("salability", {}).get("status", "")
                        avail_obj = sp.get("availability", {})
                        if sal_status == "SOLD_OUT" or avail_obj.get("isAvailable") is False:
                            v_in_stock = False
                        # Price
                        pricings = sp.get("pricings", [])
                        if pricings and isinstance(pricings, list):
                            p_curr = pricings[0].get("sellingRetail", {}).get("price")
                            p_base = pricings[0].get("baseRetail", {}).get("price")
                            if p_curr:
                                v_current_price = self._to_float(p_curr)
                            if p_base:
                                v_original_price = self._to_float(p_base)

                    is_on_sale = bool(v_original_price and v_current_price and v_original_price > v_current_price)

                    variant = ProductVariant(
                        sku=sku_id,
                        rms_sku_id=sku_id,
                        upc=upc_val,
                        gtin=upc_val,
                        color_id=color_id,
                        color_name=color_name,
                        size_id=it.get("sizeDimension1", {}).get("code", ""),
                        size_name=size_name,
                        current_price=v_current_price,
                        original_price=v_original_price,
                        currency=currency,
                        is_on_sale=is_on_sale,
                        in_stock=v_in_stock,
                        image_url=color_primary_img
                    )
                    variants.append(variant)

        if variants:
            overall_in_stock = any(v.in_stock for v in variants)

        primary_image = images[0] if images else None
        is_on_sale = bool(original_price and current_price and original_price > current_price)

        return ProductDetail(
            url=url,
            product_id=str(entity_id),
            style_id=str(entity.get("legacyStyleGroupId") or entity_id),
            title=title,
            brand=brand,
            category=entity.get("webPathAlias") or "",
            description=description,
            details_and_care=details_list,
            current_price=current_price,
            original_price=original_price,
            price_range=price_range,
            currency=currency,
            is_on_sale=is_on_sale,
            in_stock=overall_in_stock,
            rating=rating_val,
            review_count=review_count,
            all_colors=all_colors,
            all_sizes=all_sizes,
            images=images,
            primary_image=primary_image,
            variants=variants,
            raw_metadata={"source": "PRODUCT_DISPLAY_ENTITY", "entityId": entity_id}
        )

    def _parse_legacy_product_node(self, product_node: Dict[str, Any], view_data: Dict[str, Any], config: Dict[str, Any], url: str) -> ProductDetail:
        """Parse legacy viewData / style dictionary structure"""
        style_id = str(product_node.get("id") or product_node.get("styleId") or "")
        title = product_node.get("name") or product_node.get("productTitle") or product_node.get("title")
        
        brand_field = product_node.get("brand")
        if isinstance(brand_field, dict):
            brand = brand_field.get("name")
        elif isinstance(brand_field, str):
            brand = brand_field
        else:
            brand = product_node.get("brandName")
            
        category = product_node.get("categoryName") or product_node.get("canonicalCategoryPath") or ""
        description = product_node.get("description") or product_node.get("longDescription") or ""
        
        details_list: List[str] = []
        features = product_node.get("features") or product_node.get("sellingPoints") or product_node.get("detailsAndCare", {}).get("features")
        if isinstance(features, list):
            for f in features:
                if isinstance(f, str):
                    details_list.append(f)
                elif isinstance(f, dict) and "label" in f:
                    details_list.append(f["label"])
        elif isinstance(features, str):
            details_list.append(features)

        rating_node = product_node.get("rating") or product_node.get("customerReviews") or {}
        rating_val = None
        review_count = None
        if isinstance(rating_node, dict):
            rating_val = rating_node.get("averageRating") or rating_node.get("rating") or rating_node.get("ratingValue")
            review_count = rating_node.get("reviewCount") or rating_node.get("totalReviewCount")

        price_info = product_node.get("price") or product_node.get("pricing") or {}
        current_price = None
        original_price = None
        currency = "USD"
        is_on_sale = False
        price_range = None

        if isinstance(price_info, dict):
            current_price = self._to_float(
                price_info.get("currentPrice")
                or price_info.get("minCurrentPrice")
                or price_info.get("salePrice")
                or price_info.get("value")
            )
            original_price = self._to_float(
                price_info.get("originalPrice")
                or price_info.get("maxOriginalPrice")
                or price_info.get("regularPrice")
            )
            currency = price_info.get("currencyCode") or price_info.get("currency") or "USD"
            is_on_sale = bool(price_info.get("isSale") or (original_price and current_price and original_price > current_price))
            if price_info.get("minCurrentPrice") and price_info.get("maxCurrentPrice") and price_info.get("minCurrentPrice") != price_info.get("maxCurrentPrice"):
                price_range = f"${price_info.get('minCurrentPrice')} - ${price_info.get('maxCurrentPrice')}"

        images = []
        media_node = product_node.get("media") or product_node.get("images") or {}
        if isinstance(media_node, dict):
            for group in ("desktopImages", "styleImages", "gallery", "images"):
                img_list = media_node.get(group, [])
                if isinstance(img_list, list):
                    for img in img_list:
                        url_val = img if isinstance(img, str) else img.get("url") or img.get("src") or img.get("large")
                        if url_val and url_val not in images:
                            images.append(self._normalize_url(url_val))
        elif isinstance(media_node, list):
            for img in media_node:
                url_val = img if isinstance(img, str) else img.get("url") or img.get("src")
                if url_val and url_val not in images:
                    images.append(self._normalize_url(url_val))

        primary_image = images[0] if images else None

        variants: List[ProductVariant] = []
        all_colors: List[str] = []
        all_sizes: List[str] = []

        colors_data = product_node.get("colors") or product_node.get("colorOptions") or []
        color_map: Dict[str, Dict[str, Any]] = {}
        if isinstance(colors_data, list):
            for c in colors_data:
                c_id = str(c.get("id") or c.get("colorId") or "")
                c_name = c.get("name") or c.get("colorName") or ""
                if c_name and c_name not in all_colors:
                    all_colors.append(c_name)
                swatch = c.get("swatchUrl") or c.get("thumbnailUrl") or (c.get("media", {}).get("swatchImage") if isinstance(c.get("media"), dict) else None)
                color_map[c_id] = {
                    "name": c_name,
                    "swatch": self._normalize_url(swatch) if swatch else None
                }

        sizes_data = product_node.get("sizes") or product_node.get("sizeOptions") or []
        size_map: Dict[str, str] = {}
        if isinstance(sizes_data, list):
            for s in sizes_data:
                s_id = str(s.get("id") or s.get("sizeId") or "")
                s_name = s.get("name") or s.get("sizeName") or s.get("displayValue") or ""
                if s_name and s_name not in all_sizes:
                    all_sizes.append(s_name)
                size_map[s_id] = s_name

        skus_data = product_node.get("skus") or view_data.get("skus") or {}
        skus_list = []
        if isinstance(skus_data, dict):
            skus_list = list(skus_data.values())
        elif isinstance(skus_data, list):
            skus_list = skus_data

        for sku in skus_list:
            if not isinstance(sku, dict):
                continue
            sku_id = str(sku.get("id") or sku.get("rmsSkuId") or sku.get("skuId") or "")
            rms_sku_id = str(sku.get("rmsSkuId") or sku.get("id") or "")
            upc = str(sku.get("upc") or sku.get("gtin") or "")
            gtin = upc

            c_id = str(sku.get("colorId") or "")
            c_info = color_map.get(c_id, {})
            c_name = sku.get("colorName") or c_info.get("name") or ""
            c_swatch = c_info.get("swatch")
            if c_name and c_name not in all_colors:
                all_colors.append(c_name)

            s_id = str(sku.get("sizeId") or "")
            s_name = sku.get("sizeName") or size_map.get(s_id) or ""
            if s_name and s_name not in all_sizes:
                all_sizes.append(s_name)

            is_available = sku.get("isAvailable", True)
            if "isSoldOut" in sku:
                is_available = not sku.get("isSoldOut")
            if "inventory" in sku:
                inv = sku.get("inventory")
                if isinstance(inv, dict):
                    is_available = inv.get("isAvailable", is_available)
            
            v_price_info = sku.get("price") or sku.get("pricing") or {}
            v_curr_price = current_price
            v_orig_price = original_price
            v_is_sale = is_on_sale
            if isinstance(v_price_info, dict):
                if "currentPrice" in v_price_info or "value" in v_price_info:
                    v_curr_price = self._to_float(v_price_info.get("currentPrice") or v_price_info.get("value"))
                if "originalPrice" in v_price_info:
                    v_orig_price = self._to_float(v_price_info.get("originalPrice"))
                v_is_sale = bool(v_price_info.get("isSale") or (v_orig_price and v_curr_price and v_orig_price > v_curr_price))

            sku_img = sku.get("imageUrl") or sku.get("image") or primary_image

            variant = ProductVariant(
                sku=sku_id,
                rms_sku_id=rms_sku_id,
                upc=upc,
                gtin=gtin,
                color_id=c_id,
                color_name=c_name,
                color_swatch_url=c_swatch,
                size_id=s_id,
                size_name=s_name,
                current_price=v_curr_price,
                original_price=v_orig_price,
                currency=currency,
                is_on_sale=v_is_sale,
                in_stock=is_available,
                image_url=self._normalize_url(sku_img) if sku_img else None,
            )
            variants.append(variant)

        overall_in_stock = any(v.in_stock for v in variants) if variants else product_node.get("isAvailable", True)

        return ProductDetail(
            url=url,
            product_id=style_id,
            style_id=style_id,
            title=title,
            brand=brand,
            category=category,
            description=description,
            details_and_care=details_list,
            current_price=current_price,
            original_price=original_price,
            price_range=price_range,
            currency=currency,
            is_on_sale=is_on_sale,
            in_stock=overall_in_stock,
            rating=self._to_float(rating_val),
            review_count=int(review_count) if review_count is not None else None,
            all_colors=all_colors,
            all_sizes=all_sizes,
            images=images,
            primary_image=primary_image,
            variants=variants,
            raw_metadata={"source": "LEGACY_VIEWDATA", "styleId": style_id}
        )

    def _parse_from_next_data(self, next_data: Dict[str, Any], url: str) -> Optional[ProductDetail]:
        try:
            props = next_data.get("props", {}).get("pageProps", {})
            return self._parse_from_initial_config(props, url)
        except Exception:
            return None

    def _parse_from_json_ld(self, soup: BeautifulSoup, url: str) -> Optional[ProductDetail]:
        scripts = soup.find_all("script", type="application/ld+json")
        for s in scripts:
            if not s.string:
                continue
            try:
                data = json.loads(s.string)
                items = data if isinstance(data, list) else [data]
                for item in items:
                    if item.get("@type") == "Product":
                        return self._convert_schema_product(item, url)
            except Exception:
                continue
        return None

    def _convert_schema_product(self, data: Dict[str, Any], url: str) -> ProductDetail:
        title = data.get("name")
        description = data.get("description")
        sku = data.get("sku") or ""
        gtin = data.get("gtin13") or data.get("gtin12") or data.get("gtin") or ""
        brand_val = data.get("brand")
        brand = brand_val.get("name") if isinstance(brand_val, dict) else brand_val

        images_val = data.get("image", [])
        images = [images_val] if isinstance(images_val, str) else (images_val if isinstance(images_val, list) else [])
        primary_image = images[0] if images else None

        rating_node = data.get("aggregateRating", {})
        rating_val = self._to_float(rating_node.get("ratingValue"))
        review_count = int(rating_node.get("reviewCount")) if rating_node.get("reviewCount") else None

        offers = data.get("offers", {})
        variants = []
        current_price = None
        currency = "USD"
        in_stock = True

        if isinstance(offers, dict):
            if offers.get("@type") == "AggregateOffer":
                current_price = self._to_float(offers.get("lowPrice") or offers.get("price"))
                currency = offers.get("priceCurrency", "USD")
                offers_list = offers.get("offers", [])
                if isinstance(offers_list, list):
                    for off in offers_list:
                        v = self._convert_schema_offer(off, default_sku=sku, default_gtin=gtin)
                        if v:
                            variants.append(v)
            else:
                current_price = self._to_float(offers.get("price"))
                currency = offers.get("priceCurrency", "USD")
                avail = offers.get("availability", "")
                in_stock = "InStock" in avail
                variants.append(self._convert_schema_offer(offers, default_sku=sku, default_gtin=gtin))
        elif isinstance(offers, list):
            for off in offers:
                v = self._convert_schema_offer(off, default_sku=sku, default_gtin=gtin)
                if v:
                    variants.append(v)
            if variants:
                current_price = variants[0].current_price
                in_stock = any(v.in_stock for v in variants)

        return ProductDetail(
            url=url,
            product_id=sku,
            style_id=sku,
            title=title,
            brand=brand,
            description=description,
            current_price=current_price,
            currency=currency,
            in_stock=in_stock,
            rating=rating_val,
            review_count=review_count,
            images=images,
            primary_image=primary_image,
            variants=[v for v in variants if v is not None],
            raw_metadata={"source": "JSON-LD"}
        )

    def _convert_schema_offer(self, offer: Dict[str, Any], default_sku: str = "", default_gtin: str = "") -> Optional[ProductVariant]:
        if not isinstance(offer, dict):
            return None
        price = self._to_float(offer.get("price"))
        currency = offer.get("priceCurrency", "USD")
        avail = offer.get("availability", "")
        in_stock = "InStock" in avail
        sku = offer.get("sku") or default_sku or ""
        gtin = offer.get("gtin13") or offer.get("gtin12") or offer.get("gtin") or default_gtin or ""
        return ProductVariant(
            sku=sku,
            upc=gtin,
            gtin=gtin,
            current_price=price,
            currency=currency,
            in_stock=in_stock
        )

    def _parse_from_dom(self, soup: BeautifulSoup, url: str) -> ProductDetail:
        title_el = soup.find("h1") or soup.find(class_=re.compile(r"title|productName", re.I))
        title = title_el.get_text(strip=True) if title_el else ""

        brand_el = soup.find(class_=re.compile(r"brandName|brand", re.I))
        brand = brand_el.get_text(strip=True) if brand_el else ""

        price_el = soup.find(class_=re.compile(r"price|salePrice|regularPrice", re.I))
        price_text = price_el.get_text(strip=True) if price_el else ""
        price_match = re.search(r"[\$£€]?\s*(\d+(\.\d{2})?)", price_text)
        current_price = float(price_match.group(1)) if price_match else None

        desc_el = soup.find("div", class_=re.compile(r"description|details", re.I))
        desc = desc_el.get_text(separator="\n", strip=True) if desc_el else ""

        images = []
        for img in soup.find_all("img", src=True):
            src = img.get("src", "")
            if "media" in src or "sr3" in src or "images" in src:
                norm = self._normalize_url(src)
                if norm not in images and not norm.endswith(".svg"):
                    images.append(norm)

        return ProductDetail(
            url=url,
            title=title,
            brand=brand,
            description=desc,
            current_price=current_price,
            images=images,
            primary_image=images[0] if images else None,
            raw_metadata={"source": "DOM_FALLBACK"}
        )

    def _enrich_with_json_ld(self, soup: BeautifulSoup, product: ProductDetail):
        if product.rating is not None and product.review_count is not None and product.description and product.brand:
            return
        ld_prod = self._parse_from_json_ld(soup, product.url)
        if ld_prod:
            if not product.description and ld_prod.description:
                product.description = ld_prod.description
            if product.rating is None and ld_prod.rating is not None:
                product.rating = ld_prod.rating
            if product.review_count is None and ld_prod.review_count is not None:
                product.review_count = ld_prod.review_count
            if (not product.brand or product.brand == "Unknown") and ld_prod.brand:
                product.brand = ld_prod.brand

    def _enrich_with_dom(self, soup: BeautifulSoup, product: ProductDetail):
        if not product.details_and_care:
            details_el = soup.find_all("li", class_=re.compile(r"feature|bullet|detail", re.I))
            if details_el:
                product.details_and_care = [li.get_text(strip=True) for li in details_el]

    def _find_deep_product_node(self, d: Any) -> Optional[Dict[str, Any]]:
        if isinstance(d, dict):
            if ("styleId" in d or "rmsSkuId" in d or "productTitle" in d) and ("price" in d or "skus" in d or "name" in d):
                return d
            for v in d.values():
                res = self._find_deep_product_node(v)
                if res:
                    return res
        elif isinstance(d, list):
            for item in d:
                res = self._find_deep_product_node(item)
                if res:
                    return res
        return None

    @staticmethod
    def _to_float(val: Any) -> Optional[float]:
        if val is None:
            return None
        if isinstance(val, (int, float)):
            return float(val)
        if isinstance(val, str):
            clean = re.sub(r"[^\d.]", "", val)
            try:
                return float(clean)
            except ValueError:
                return None
        return None

    @staticmethod
    def _normalize_url(url: Optional[str]) -> str:
        if not url:
            return ""
        if url.startswith("//"):
            return "https:" + url
        return url

