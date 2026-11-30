import unittest
from parser import CatalogParser


class TestCatalogParser(unittest.TestCase):

    def setUp(self):
        self.parser = CatalogParser()

    def test_parse_initial_config(self):
        mock_html = """
        <!DOCTYPE html>
        <html>
        <head><title>Test Catalog Product</title></head>
        <body>
            <script id="__INITIAL_CONFIG__" type="application/json">
            {
                "viewData": {
                    "productDetails": {
                        "id": "7654321",
                        "styleId": "7654321",
                        "productTitle": "Classic Leather Oxford",
                        "brandName": "Cole Haan",
                        "categoryName": "Men's Shoes",
                        "description": "A timeless cap-toe oxford crafted from rich leather with responsive cushioning.",
                        "features": [
                            "Lace-up style",
                            "Cushioned footbed with arch support",
                            "Leather upper/textile lining/rubber sole"
                        ],
                        "price": {
                            "currentPrice": 160.00,
                            "originalPrice": 220.00,
                            "currencyCode": "USD",
                            "isSale": true
                        },
                        "rating": {
                            "averageRating": 4.7,
                            "reviewCount": 184
                        },
                        "media": {
                            "desktopImages": [
                                "https://cdn.example.com/id/sr3/sample1.jpg",
                                "https://cdn.example.com/id/sr3/sample2.jpg"
                            ]
                        },
                        "colors": [
                            {"id": "c1", "name": "British Tan", "swatchUrl": "https://cdn.example.com/swatch1.jpg"},
                            {"id": "c2", "name": "Black Leather", "swatchUrl": "https://cdn.example.com/swatch2.jpg"}
                        ],
                        "sizes": [
                            {"id": "s9", "name": "9 US"},
                            {"id": "s10", "name": "10 US"}
                        ],
                        "skus": [
                            {
                                "id": "sku101",
                                "rmsSkuId": "rms_101",
                                "upc": "012345678901",
                                "colorId": "c1",
                                "colorName": "British Tan",
                                "sizeId": "s9",
                                "sizeName": "9 US",
                                "isAvailable": true,
                                "price": {"currentPrice": 160.00, "originalPrice": 220.00}
                            },
                            {
                                "id": "sku102",
                                "rmsSkuId": "rms_102",
                                "upc": "012345678902",
                                "colorId": "c1",
                                "colorName": "British Tan",
                                "sizeId": "s10",
                                "sizeName": "10 US",
                                "isAvailable": false,
                                "price": {"currentPrice": 160.00, "originalPrice": 220.00}
                            },
                            {
                                "id": "sku103",
                                "rmsSkuId": "rms_103",
                                "upc": "012345678903",
                                "colorId": "c2",
                                "colorName": "Black Leather",
                                "sizeId": "s9",
                                "sizeName": "9 US",
                                "isAvailable": true,
                                "price": {"currentPrice": 160.00, "originalPrice": 220.00}
                            }
                        ]
                    }
                }
            }
            </script>
        </body>
        </html>
        """
        product = self.parser.parse(mock_html, "https://example.com/s/sample-shoe/7654321")

        self.assertEqual(product.title, "Classic Leather Oxford")
        self.assertEqual(product.brand, "Cole Haan")
        self.assertEqual(product.product_id, "7654321")
        self.assertEqual(product.current_price, 160.0)
        self.assertEqual(product.original_price, 220.0)
        self.assertTrue(product.is_on_sale)
        self.assertEqual(product.rating, 4.7)
        self.assertEqual(product.review_count, 184)
        self.assertTrue(product.in_stock)
        self.assertEqual(len(product.variants), 3)

        v1 = product.variants[0]
        self.assertEqual(v1.upc, "012345678901")
        self.assertEqual(v1.color_name, "British Tan")
        self.assertEqual(v1.size_name, "9 US")
        self.assertTrue(v1.in_stock)

        v2 = product.variants[1]
        self.assertEqual(v2.upc, "012345678902")
        self.assertFalse(v2.in_stock)

        flat = product.to_flat_rows()
        self.assertEqual(len(flat), 3)
        self.assertEqual(flat[0]["UPC / GTIN"], '="012345678901"')
        self.assertEqual(flat[0]["Variant In Stock"], "Yes")
        self.assertEqual(flat[1]["Variant In Stock"], "No")

    def test_parse_json_ld(self):
        mock_html = """
        <!DOCTYPE html>
        <html>
        <head>
            <script type="application/ld+json">
            {
                "@context": "http://schema.org",
                "@type": "Product",
                "name": "Silk Blend Button-Up Shirt",
                "sku": "987654",
                "gtin13": "0987654321012",
                "brand": {"@type": "Brand", "name": "Vince"},
                "description": "Fluid silk shirt tailored with clean lines.",
                "image": "https://cdn.example.com/id/shirt.jpg",
                "offers": {
                    "@type": "Offer",
                    "price": "295.00",
                    "priceCurrency": "USD",
                    "availability": "http://schema.org/InStock"
                },
                "aggregateRating": {
                    "@type": "AggregateRating",
                    "ratingValue": "4.9",
                    "reviewCount": "42"
                }
            }
            </script>
        </head>
        <body></body>
        </html>
        """
        product = self.parser.parse(mock_html, "https://example.com/s/shirt/987654")
        self.assertEqual(product.title, "Silk Blend Button-Up Shirt")
        self.assertEqual(product.brand, "Vince")
        self.assertEqual(product.current_price, 295.0)
        self.assertEqual(product.rating, 4.9)
        self.assertEqual(product.review_count, 42)
        self.assertTrue(product.in_stock)
        self.assertEqual(len(product.variants), 1)
        self.assertEqual(product.variants[0].upc, "0987654321012")


if __name__ == "__main__":
    unittest.main()
