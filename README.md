# Batch 16 Pharma Web Scraper

Scrapes drug catalog HTML pages, cleans the data, exports a CSV and loads it into PostgreSQL.

## Setup
1. Run `python -m pip install -r requirements.txt`
2. Copy `config/settings.example.ini` to `config/settings.ini` and add your database password.

## Run
`python src/scrape_pharma_catalog.py`

## Test HTTP mode
1. Set `use_local_files = false` in `config/settings.ini`
2. Run `python -m http.server 8000` in one terminal
3. Run the script in a second terminal

## Output
- `output/scraped_drug_catalog.csv`
- Table `stg_scraped_drug_catalog` (5 records, 4 cold-chain)
- `logs/web_scraper.log`