import argparse
import sys
import logging
from api import CatalogExtractor

if sys.stdout and hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if sys.stderr and hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)]
)


def print_product_summary(product):
    print("\n" + "=" * 60)
    print("📦 PRODUCT SUMMARY")
    print("=" * 60)
    print(f"• Title:          {product.title}")
    print(f"• Brand:          {product.brand}")
    print(f"• Product ID/SKU: {product.product_id or product.style_id}")
    print(f"• Price:          ${product.current_price or 'N/A'} {product.currency}" + (f" (Original: ${product.original_price})" if product.original_price else ""))
    print(f"• Stock Status:   {'✅ IN STOCK' if product.in_stock else '❌ OUT OF STOCK'}")
    print(f"• Rating:         {product.rating or 'N/A'} ★ ({product.review_count or 0} reviews)")
    print(f"• Colors ({len(product.all_colors)}):     {', '.join(product.all_colors) if product.all_colors else 'N/A'}")
    print(f"• Sizes ({len(product.all_sizes)}):      {', '.join(product.all_sizes) if product.all_sizes else 'N/A'}")
    print(f"• Total Variants: {len(product.variants)}")

    if product.variants:
        print("\n🔍 SAMPLE VARIANTS (UPC / SKU / Size / Color / Stock):")
        print("-" * 60)
        for v in product.variants[:8]:
            stock_mark = "In Stock" if v.in_stock else "Out of Stock"
            upc_str = f"UPC: {v.upc}" if v.upc else f"SKU: {v.sku}"
            print(f"  - [{stock_mark}] Color: {v.color_name or 'N/A'} | Size: {v.size_name or 'N/A'} | {upc_str} | ${v.current_price or product.current_price}")
        if len(product.variants) > 8:
            print(f"  ... and {len(product.variants) - 8} more variants.")
    print("=" * 60 + "\n")


def main():
    parser = argparse.ArgumentParser(
        description="CatalogPulse Product Data Extractor CLI",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python cli.py --url "https://example.com/s/sample-product/12345"
  python cli.py --url "https://example.com/s/sample-product/12345" --output product.json
  python cli.py --file input_urls.txt --output results.csv --format csv --concurrency 4
        """
    )
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("-u", "--url", type=str, help="Single product URL to extract")
    group.add_argument("-f", "--file", type=str, help="Text file containing list of product URLs (one per line)")

    parser.add_argument("-o", "--output", type=str, help="Output file path (e.g. output.json, output.csv)")
    parser.add_argument("--format", type=str, choices=["json", "csv", "excel", "jsonl"], default="json", help="Export format (default: json)")
    parser.add_argument("--concurrency", type=int, default=4, help="Parallel workers for batch extraction (default: 4)")
    parser.add_argument("--proxy", type=str, default=None, help="HTTP/HTTPS proxy string (e.g. http://user:pass@host:port)")

    args = parser.parse_args()

    extractor = CatalogExtractor(proxy=args.proxy, use_browser=True)

    try:
        if args.url:
            prod = extractor.extract(args.url)
            if prod:
                print_product_summary(prod)
                if args.output:
                    extractor.export(prod, args.output, format=args.format)
                    print(f"✨ Product data successfully saved to: {args.output}")
            else:
                print("❌ Could not extract product data.")

        elif args.file:
            with open(args.file, "r", encoding="utf-8") as f:
                urls = [line.strip() for line in f if line.strip() and not line.startswith("#")]
            print(f"🚀 Loaded {len(urls)} URLs from {args.file}")
            products = extractor.extract_batch(urls, max_concurrency=args.concurrency)

            output_file = args.output or f"catalog_extracted_{args.format}.{args.format if args.format != 'excel' else 'xlsx'}"
            extractor.export(products, output_file, format=args.format)
            print(f"✨ Successfully extracted {len(products)} products and saved to: {output_file}")
    finally:
        extractor.close()


if __name__ == "__main__":
    main()
