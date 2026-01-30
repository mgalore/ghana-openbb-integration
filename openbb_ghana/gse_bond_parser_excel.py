#!/usr/bin/env python3
"""
GSE Bond Parser (Excel Version)
Downloads the latest Daily Trading Report from GFIM website and extracts
'Volume Traded' and 'Closing Yields' for 2-year and 5-year bonds.
"""

import pandas as pd
import requests
import os
import logging
from typing import Optional
from datetime import datetime
from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.chrome.service import Service
from webdriver_manager.chrome import ChromeDriverManager
import time

# Use uvicorn logger for FastAPI integration
logger = logging.getLogger("uvicorn.error")

class GSEBondParserExcel:
    def __init__(self, headless: bool = True):
        self.base_url = "https://gfim.com.gh/daily-trading-reports/"
        self.headless = headless
        self.download_dir = "downloads"
        os.makedirs(self.download_dir, exist_ok=True)

    def _setup_driver(self):
        """Setup Chrome driver"""
        chrome_options = Options()
        if self.headless:
            chrome_options.add_argument('--headless')
        chrome_options.add_argument('--no-sandbox')
        chrome_options.add_argument('--disable-dev-shm-usage')
        chrome_options.add_argument('--disable-gpu')
        
        service = Service(ChromeDriverManager().install())
        driver = webdriver.Chrome(service=service, options=chrome_options)
        return driver

    def get_latest_report_url(self):
        """Find the latest Excel report URL using Selenium"""
        driver = None
        try:
            logger.info(f"Checking {self.base_url} for latest report...")
            driver = self._setup_driver()
            driver.get(self.base_url)
            time.sleep(5)  # Wait for dynamic content
            
            links = driver.find_elements("tag name", "a")
            for link in links:
                href = link.get_attribute("href")
                if href and (".xlsx" in href.lower() or ".xls" in href.lower()):
                    logger.info(f"Found report: {href}")
                    return href
            
            logger.warning("No Excel reports found")
            return None
            
        except Exception as e:
            logger.error(f"Error finding report URL: {e}")
            return None
        finally:
            if driver:
                driver.quit()

    def download_report(self, url):
        """Download the Excel file"""
        try:
            filename = url.split('/')[-1]
            filepath = os.path.join(self.download_dir, filename)
            
            logger.info(f"Downloading {url} to {filepath}...")
            response = requests.get(url)
            response.raise_for_status()
            
            with open(filepath, 'wb') as f:
                f.write(response.content)
                
            return filepath
        except Exception as e:
            logger.error(f"Error downloading report: {e}")
            return None

    def parse_excel(self, filepath):
        """Parse the Excel file and extract bond data"""
        try:
            logger.info(f"Parsing {filepath}...")
            xl = pd.ExcelFile(filepath)
            
            # Find the correct sheet
            target_sheet = None
            for sheet in xl.sheet_names:
                if 'GOG NOTES AND BONDS' in str(sheet).upper():
                    target_sheet = sheet
                    break
            
            if not target_sheet:
                logger.warning("Could not find 'GOG NOTES AND BONDS' sheet")
                return {}
                
            logger.info(f"Using sheet: {target_sheet}")
            
            # Read with no header first to find the correct row
            raw_df = pd.read_excel(filepath, sheet_name=target_sheet, header=None)
            
            # Find the header row dynamically
            header_row_idx: Optional[int] = None
            for idx in range(len(raw_df)):
                row_str = str(raw_df.iloc[idx].values).upper()
                if 'TENOR' in row_str and 'VOLUME' in row_str:
                    header_row_idx = idx
                    break
            
            if header_row_idx is None:
                logger.warning("Could not find header row with 'TENOR' and 'VOLUME'")
                return {}
                
            logger.info(f"Found header at row {header_row_idx}")
            
            # Set header and slice data
            df = raw_df.iloc[header_row_idx + 1:].copy()
            df.columns = pd.Index(raw_df.iloc[header_row_idx].values)
            df = df.reset_index(drop=True)
            
            # Clean column names
            df.columns = pd.Index([str(c).strip().replace('\n', ' ') for c in df.columns])
            
            # Ensure df is a DataFrame (type assertion for type checker)
            assert isinstance(df, pd.DataFrame)
            return self._extract_target_bonds(df)
            
        except Exception as e:
            logger.error(f"Error parsing Excel: {e}")
            return {}

    def _extract_target_bonds(self, df: pd.DataFrame):
        """Extract data for 2-year and 5-year bonds (GC-2 and GC-5)"""
        results = {}
        
        # Identify columns
        cols = df.columns
        tenor_col = next((c for c in cols if 'TENOR' in c.upper()), None)
        vol_col = next((c for c in cols if 'VOLUME' in c.upper()), None)
        open_col = next((c for c in cols if 'OPENING' in c.upper() and 'YIELD' in c.upper()), None)
        high_col = next((c for c in cols if 'HIGH' in c.upper() and 'YIELD' in c.upper()), None)
        low_col = next((c for c in cols if 'LOW' in c.upper() and 'YIELD' in c.upper()), None)
        close_col = next((c for c in cols if 'CLOSING' in c.upper() and 'YIELD' in c.upper()), None)
        date_col = next((c for c in cols if 'APPLICABLE' in c.upper() and 'DATE' in c.upper()), None)
        
        if not (tenor_col and vol_col and close_col):
            logger.warning(f"Could not identify all required columns. Found: {cols}")
            return {}
            
        for _, row in df.iterrows():
            tenor = str(row[tenor_col]).strip().upper()
            
            if 'GC-2' in tenor or 'GC-5' in tenor:
                label = '2 Year' if 'GC-2' in tenor else '5 Year'
                
                # Standardize date
                raw_date = row[date_col] if date_col and pd.notna(row[date_col]) else datetime.now()
                if isinstance(raw_date, datetime):
                    date_str = raw_date.strftime('%Y-%m-%d')
                elif isinstance(raw_date, str) and raw_date.lower() != 'nan':
                    date_str = raw_date.split(' ')[0]
                else:
                    date_str = datetime.now().strftime('%Y-%m-%d')

                results[label] = pd.DataFrame([{
                    'date': date_str,
                    'open': pd.to_numeric(row[open_col], errors='coerce') if open_col else None,
                    'high': pd.to_numeric(row[high_col], errors='coerce') if high_col else None,
                    'low': pd.to_numeric(row[low_col], errors='coerce') if low_col else None,
                    'close': pd.to_numeric(row[close_col], errors='coerce'),
                    'volume': pd.to_numeric(row[vol_col], errors='coerce') if pd.notna(row[vol_col]) else 0
                }])
                
        return results

    def run(self):
        """Main execution flow"""
        url = self.get_latest_report_url()
        if not url:
            return {}
        
        filepath = self.download_report(url)
        if not filepath:
            return {}
        
        data = self.parse_excel(filepath)
        
        print("\n" + "="*50)
        print("GSE BOND DATA EXTRACTED (OPENBB STANDARD)")
        print("="*50)
        
        for tenor, df in data.items():
            print(f"\n{tenor} Bond:")
            print(df.to_string(index=False))
                
        print("\n" + "="*50)
        print(f"Source: {url}")
        print("="*50)
        
        return data
        
        # Cleanup
        # os.remove(filepath)

def main():
    # Configure logging for standalone execution
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
    )
    
    parser = GSEBondParserExcel()
    parser.run()

if __name__ == "__main__":
    main()
