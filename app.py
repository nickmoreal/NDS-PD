import streamlit as st
import pandas as pd
import json
from api import CatalogExtractor

st.set_page_config(
    page_title="CatalogPulse - Product Data Extractor",
    page_icon="⚡",
    layout="wide"
)

st.title("⚡ CatalogPulse - Product Data Extractor")
st.markdown("Extract complete product specifications, pricing, stock levels, UPC/GTIN barcodes, size/color variant matrix, and high-res media.")

st.sidebar.header("⚙️ Configuration")
concurrency = st.sidebar.slider("Parallel Workers", min_value=1, max_value=8, value=4)
proxy_url = st.sidebar.text_input("Proxy URL (optional)", placeholder="http://username:password@ip:port")
timeout = st.sidebar.slider("Timeout (seconds)", min_value=10, max_value=60, value=35)

extractor = CatalogExtractor(proxy=proxy_url if proxy_url else None, use_browser=True, timeout=timeout)

tab1, tab2 = st.tabs(["Single Product URL", "Batch Extractor"])

with tab1:
    st.subheader("Extract Single Product")
    url_input = st.text_input(
        "Product URL",
        placeholder="https://example.com/s/sample-product/1234567"
    )

    if st.button("🚀 Extract Product Details", key="single_extract"):
        if not url_input:
            st.warning("Please enter a valid product URL.")
        else:
            with st.spinner("Extracting product information..."):
                try:
                    product = extractor.extract(url_input)
                    if not product:
                        st.error("Could not extract product data.")
                    else:
                        st.success("✅ Extraction Successful!")

                        col1, col2 = st.columns([1, 2])

                        with col1:
                            if product.primary_image:
                                st.image(product.primary_image, use_container_width=True, caption=product.title)
                            elif product.images:
                                st.image(product.images[0], use_container_width=True, caption=product.title)

                        with col2:
                            st.subheader(product.title or "Untitled Product")
                            st.markdown(f"**Brand:** {product.brand or 'N/A'}")
                            st.markdown(f"**Product ID / SKU:** `{product.product_id or product.style_id or 'N/A'}`")

                            price_display = f"${product.current_price:.2f} {product.currency}" if product.current_price else "N/A"
                            if product.original_price and product.original_price > (product.current_price or 0):
                                price_display += f" ~~(Original: ${product.original_price:.2f})~~ 🔥 SALE"
                            st.markdown(f"**Price:** {price_display}")

                            stock_status = "🟢 In Stock" if product.in_stock else "🔴 Out of Stock"
                            st.markdown(f"**Overall Stock:** {stock_status}")

                            if product.rating:
                                st.markdown(f"**Rating:** ⭐ {product.rating} / 5.0 ({product.review_count or 0} reviews)")

                            if product.all_colors:
                                st.markdown(f"**Available Colors ({len(product.all_colors)}):** {', '.join(product.all_colors)}")
                            if product.all_sizes:
                                st.markdown(f"**Available Sizes ({len(product.all_sizes)}):** {', '.join(product.all_sizes)}")

                        with st.expander("📖 Product Description & Care Details"):
                            if product.description:
                                st.markdown(product.description)
                            if product.details_and_care:
                                st.markdown("**Features & Details:**")
                                for bullet in product.details_and_care:
                                    st.markdown(f"- {bullet}")

                        st.subheader(f"📋 Variants & Barcodes ({len(product.variants)} SKUs)")
                        flat_rows = product.to_flat_rows()
                        if flat_rows:
                            df = pd.DataFrame(flat_rows)
                            display_cols = [c for c in ["Color", "Size", "SKU", "UPC / GTIN", "Variant Current Price", "Variant In Stock"] if c in df.columns]
                            st.dataframe(df[display_cols] if display_cols else df, use_container_width=True)

                        st.subheader("💾 Export Extracted Data")
                        down_col1, down_col2 = st.columns(2)
                        with down_col1:
                            json_str = json.dumps(product.to_dict(), indent=2, ensure_ascii=False)
                            st.download_button(
                                label="📥 Download JSON",
                                data=json_str,
                                file_name=f"catalog_{product.product_id or 'product'}.json",
                                mime="application/json"
                            )
                        with down_col2:
                            csv_data = pd.DataFrame(flat_rows).to_csv(index=False).encode('utf-8-sig')
                            st.download_button(
                                label="📥 Download CSV (with variants & UPC)",
                                data=csv_data,
                                file_name=f"catalog_{product.product_id or 'product'}.csv",
                                mime="text/csv"
                            )

                except Exception as e:
                    st.error(f"Error extracting product details: {e}")

with tab2:
    st.subheader("Batch URLs Extractor")
    urls_text = st.text_area("Paste Product URLs (one per line):", height=150)
    uploaded_file = st.file_uploader("Or upload a .txt file with URLs", type=["txt"])

    if st.button("🚀 Start Batch Extraction", key="batch_extract"):
        urls = []
        if urls_text.strip():
            urls.extend([line.strip() for line in urls_text.splitlines() if line.strip()])
        if uploaded_file is not None:
            file_contents = uploaded_file.read().decode("utf-8")
            urls.extend([line.strip() for line in file_contents.splitlines() if line.strip()])

        if not urls:
            st.warning("Please provide at least one URL.")
        else:
            with st.spinner(f"Extracting {len(urls)} URLs in parallel..."):
                results = extractor.extract_batch(urls, max_concurrency=concurrency)

            st.success(f"🎉 Batch extraction finished! Extracted {len(results)}/{len(urls)} products.")

            all_flat = []
            for r in results:
                all_flat.extend(r.to_flat_rows())

            if all_flat:
                df_all = pd.DataFrame(all_flat)
                st.dataframe(df_all)

                csv_all = df_all.to_csv(index=False).encode('utf-8-sig')
                st.download_button(
                    label="📥 Download All Products CSV",
                    data=csv_all,
                    file_name="catalog_batch_products.csv",
                    mime="text/csv"
                )
