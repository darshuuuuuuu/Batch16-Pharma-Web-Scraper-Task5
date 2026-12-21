######################################################################
# #  Program     : scrape_pharma_catalog.py                            #
# #  Task        : Batch 16 - Python Task 5                            #
# #  Purpose     : Scrape drug catalog HTML pages, clean the data,     #
# #                export a CSV backup and load it into PostgreSQL     #
# #  Author      : Darshana.K                                          #
# #  Mentor      : MadhanPrasad Mathivanan                             #
# #  Date        : 21-12-2026                                          #
# #  Input       : page_1.html, page_2.html, config/settings.ini       #
# #  Output      : 1 PostgreSQL table, CSV file, logs/web_scraper.log  #
# #  Run         : python src/scrape_pharma_catalog.py                 #
# ######################################################################
#
# PSEUDOCODE
# ----------
# BEGIN
#   step_1: read settings.ini, set up logging
#   step_2: connect to database, run SQL schema file
#   step_3: FOR each page, read from disk (or download over HTTP)
#   step_4: FOR each drug card:
#               IF SKU or price is missing   -> skip with warning
#               ELSE                         -> clean and keep
#               missing tag                  -> "UNKNOWN"
#               storage tag has "cold-chain" -> True, else False
#   step_5: remove duplicate SKUs (keep first)
#   step_6: save the records to CSV
#   step_7: in ONE transaction: empty the table, insert new rows
#   step_8: LOG pages parsed, records loaded, cold-chain count
# END

import configparser   # reads settings.ini
import logging        # writes log messages
import re             # cleans text using patterns
import sys            # gives access to the screen output
from pathlib import Path   # handles file paths

import pandas as pd                 # table handling and CSV
import requests                     # downloads web pages
from bs4 import BeautifulSoup       # reads HTML
from sqlalchemy import URL, create_engine, text   # database connection

# Project folder (one level above src)
ROOT = Path(__file__).resolve().parent.parent


def setup_logging(log_file):
    # Create the logs folder if it is missing
    log_file.parent.mkdir(parents=True, exist_ok=True)
    # Send every message to the screen and the log file
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)s | %(message)s",
        handlers=[logging.StreamHandler(sys.stdout),
                  logging.FileHandler(log_file, encoding="utf-8")],
    )


def fetch_page(cfg, filename):
    s = cfg["scraping"]
    # Offline mode: read the file from disk
    if s.getboolean("use_local_files"):
        return (ROOT / s["local_html_dir"] / filename).read_text(encoding="utf-8")
    # Online mode: download the page
    try:
        response = requests.get(f"{s['base_url']}/{filename}",
                                timeout=s.getint("request_timeout_sec"))
        response.raise_for_status()   # error if status is 4xx or 5xx
    except requests.RequestException as err:
        logging.error("Could not fetch %s: %s", filename, err)
        raise
    response.encoding = "utf-8"       # keeps the ° symbol correct
    return response.text


def get_text(card, selector):
    # Return the tag's text, or UNKNOWN if the tag is missing
    tag = card.select_one(selector)
    return tag.get_text(strip=True) if tag else "UNKNOWN"


def parse_page(html, page):
    records = []
    soup = BeautifulSoup(html, "html.parser")
    # Each drug is inside one "drug-card" box
    for card in soup.select("div.drug-card"):
        sku = card.get("data-sku", "").strip().upper()
        # Keep only digits and the decimal point
        price = re.sub(r"[^0-9.]", "", get_text(card, "span.unit-price"))
        if not sku or not price:
            logging.warning("Skipped a card without SKU or price on %s", page)
            continue
        # Save one clean record
        records.append({
            "sku_code": sku,
            "drug_name": get_text(card, "h2.drug-name"),
            "therapeutic_area": get_text(card, "span.therapeutic-area"),
            "dosage_form": get_text(card, "span.dosage-form"),
            "unit_price_usd": round(float(price), 2),
            "requires_cold_chain": "cold-chain" in get_text(card, "span.storage-tag").lower(),
            "stock_status": get_text(card, "span.stock-status").upper(),
            "manufacturer": get_text(card, "span.manufacturer"),
            "source_page": page,
        })
    return records


def main():
    # 1. Read settings
    cfg = configparser.ConfigParser()
    if not cfg.read(ROOT / "config" / "settings.ini"):
        raise FileNotFoundError("config/settings.ini not found")
    paths = cfg["paths"]
    setup_logging(ROOT / paths["log_file"])

    # 2. Connect to the database and create the table
    db = cfg["database"]
    engine = create_engine(URL.create(
        "postgresql+psycopg2", db["user"], db["password"],
        db["host"], db.getint("port"), db["dbname"]))
    with engine.begin() as conn:
        conn.execute(text((ROOT / paths["sql_init_file"]).read_text(encoding="utf-8")))
    logging.info("Table verified")

    # 3. Scrape every page
    pages = [p.strip() for p in cfg["scraping"]["page_files"].split(",")]
    records = []
    for page in pages:
        records += parse_page(fetch_page(cfg, page), page)

    # 4. Remove duplicate SKUs
    df = pd.DataFrame(records).drop_duplicates(subset=["sku_code"], keep="first")

    # 5. Save the CSV backup
    output = ROOT / paths["output_csv"]
    output.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(output, index=False)

    # 6. Empty the table and load again (safe to re-run)
    with engine.begin() as conn:
        conn.execute(text("TRUNCATE TABLE stg_scraped_drug_catalog"))
        df.to_sql("stg_scraped_drug_catalog", con=conn, if_exists="append", index=False)

    # 7. Log the summary
    logging.info("HTML files parsed: %d", len(pages))
    logging.info("Records loaded: %d", len(df))
    logging.info("Cold-chain items: %d", df["requires_cold_chain"].sum())


# Run main() only when this file is executed directly
if __name__ == "__main__":
    main()