#!/usr/bin/env python3
"""
Bank of Ghana Daily Interbank FX Rates Scraper
Scrapes historical USD/GHS rates and calculates 30-day volatility using Selenium.
"""

import pandas as pd
import numpy as np
from datetime import datetime, timedelta
import json
import sqlite3
from typing import Dict, List, Optional
import logging
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.chrome.service import Service
from webdriver_manager.chrome import ChromeDriverManager

# Use uvicorn logger for FastAPI integration
logger = logging.getLogger("uvicorn.error")


class BoGFXScraper:
    """Scraper for Bank of Ghana FX rates with volatility calculations"""
    
    def __init__(self, db_path: str = "bog_fx_rates.db", headless: bool = True):
        self.base_url = "https://www.bog.gov.gh/treasury-and-the-markets/daily-interbank-fx-rates/"
        self.db_path = db_path
        self.headless = headless
    
    def _setup_driver(self):
        """Setup Chrome driver with options"""
        chrome_options = Options()
        if self.headless:
            chrome_options.add_argument('--headless')
        chrome_options.add_argument('--no-sandbox')
        chrome_options.add_argument('--disable-dev-shm-usage')
        chrome_options.add_argument('--disable-gpu')
        chrome_options.add_argument('user-agent=Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7)')
        
        service = Service(ChromeDriverManager().install())
        driver = webdriver.Chrome(service=service, options=chrome_options)
        return driver
    
    def scrape_current_rates(self) -> Optional[pd.DataFrame]:
        """Scrape the current FX rates from BoG website using Selenium"""
        driver = None
        try:
            logger.info(f"Fetching data from {self.base_url}")
            driver = self._setup_driver()
            driver.get(self.base_url)
            
            # Wait for page to load
            WebDriverWait(driver, 10).until(
                EC.presence_of_element_located((By.TAG_NAME, "table"))
            )
            
            # Find all tables
            tables = driver.find_elements(By.TAG_NAME, "table")
            
            fx_data = []
            for table in tables:
                rows = table.find_elements(By.TAG_NAME, "tr")
                for row in rows:
                    cells = row.find_elements(By.TAG_NAME, "td")
                    if not cells:
                        cells = row.find_elements(By.TAG_NAME, "th")
                    
                    if cells:
                        text_data = [cell.text.strip() for cell in cells]
                        if any('USD' in text or 'US DOLLAR' in text.upper() for text in text_data):
                            fx_data.append(text_data)
            
            if fx_data:
                logger.info(f"Found {len(fx_data)} FX rate entries")
                return self._parse_fx_data(fx_data)
            
            logger.warning("No USD/GHS rates found")
            return None
            
        except Exception as e:
            logger.error(f"Error scraping rates: {e}")
            return None
        finally:
            if driver:
                driver.quit()

    def _parse_fx_data(self, fx_data: List[List[str]]) -> Optional[pd.DataFrame]:
        """Parse scraped FX data into DataFrame"""
        records = []
        for row in fx_data:
            try:
                # Extract rate and volume from row
                rate = None
                volume = 0
                numeric_values = []
                
                # Collect all numeric values from the row
                for item in row:
                    cleaned = item.replace(',', '').strip()
                    try:
                        val = float(cleaned)
                        numeric_values.append(val)
                    except ValueError:
                        continue
                
                # First numeric value in reasonable range is likely the rate
                for val in numeric_values:
                    if 1 < val < 100:  # Reasonable range for USD/GHS
                        rate = val
                        break
                
                # Look for volume (usually a larger number, millions/billions)
                for val in numeric_values:
                    if val > 100:  # Volume is typically much larger than the rate
                        volume = val
                        break
                
                if rate:
                    records.append({
                        'date': datetime.now().strftime('%Y-%m-%d'),
                        'rate': rate,
                        'open': rate,
                        'high': rate,
                        'low': rate,
                        'close': rate,
                        'volume': volume,
                        'currency_pair': 'USD/GHS',
                        'scraped_at': datetime.now().isoformat()
                    })
                    logger.debug(f"Parsed row: rate={rate}, volume={volume}")
            except Exception as e:
                logger.debug(f"Error parsing row {row}: {e}")
                continue
        
        return pd.DataFrame(records) if records else None
    
    def scrape_historical_rates(self, days: int = 30) -> Optional[pd.DataFrame]:
        """
        Scrape historical rates. 
        Note: BoG may not provide easy historical access, so we'll simulate
        by collecting daily and storing in DB over time.
        """
        # Check if we have historical data in DB
        historical_df = self.load_from_db(days)
        
        # Add today's rate
        current_df = self.scrape_current_rates()
        if current_df is not None and not current_df.empty:
            self.save_to_db(current_df)
            if historical_df is not None:
                historical_df = pd.concat([historical_df, current_df], ignore_index=True)
            else:
                historical_df = current_df
        
        return historical_df
    
    def calculate_volatility(self, df: pd.DataFrame, window: int = 30) -> Dict:
        """Calculate 30-day rolling volatility (annualized)"""
        if df is None or df.empty or len(df) < 2:
            logger.warning("Insufficient data for volatility calculation")
            return {'volatility_30d': None, 'data_points': 0}
        
        # Sort by date
        df = df.sort_values('date').copy()
        df['close'] = pd.to_numeric(df['close'], errors='coerce')
        
        # Calculate daily returns
        df['returns'] = df['close'].pct_change()
        
        # Calculate volatility (standard deviation of returns)
        # Annualized: std * sqrt(252 trading days)
        recent_returns = df['returns'].tail(window)
        volatility = recent_returns.std() * np.sqrt(252)
        
        # Additional metrics
        mean_rate = df['close'].tail(window).mean()
        min_rate = df['close'].tail(window).min()
        max_rate = df['close'].tail(window).max()
        
        return {
            'volatility_30d': round(volatility * 100, 2) if not np.isnan(volatility) else None,  # as percentage
            'mean_rate': round(mean_rate, 4) if not np.isnan(mean_rate) else None,
            'min_rate': round(min_rate, 4) if not np.isnan(min_rate) else None,
            'max_rate': round(max_rate, 4) if not np.isnan(max_rate) else None,
            'data_points': len(df),
            'date_range': f"{df['date'].min()} to {df['date'].max()}"
        }

    def save_to_db(self, df: pd.DataFrame):
        """Save rates to SQLite database"""
        try:
            conn = sqlite3.connect(self.db_path)
            
            # Create table if not exists
            conn.execute('''
                CREATE TABLE IF NOT EXISTS fx_rates (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    date TEXT NOT NULL,
                    currency_pair TEXT NOT NULL,
                    rate REAL NOT NULL,
                    scraped_at TEXT NOT NULL,
                    UNIQUE(date, currency_pair)
                )
            ''')
            
            # Insert data (ignore duplicates)
            df.to_sql('fx_rates', conn, if_exists='append', index=False)
            conn.commit()
            logger.info(f"Saved {len(df)} records to database")
            
        except sqlite3.IntegrityError:
            logger.info("Data already exists in database (duplicate)")
        except Exception as e:
            logger.error(f"Error saving to database: {e}")
        finally:
            conn.close()
    
    def load_from_db(self, days: int = 30) -> Optional[pd.DataFrame]:
        """Load historical rates from database"""
        try:
            conn = sqlite3.connect(self.db_path)
            cutoff_date = (datetime.now() - timedelta(days=days)).strftime('%Y-%m-%d')
            
            query = '''
                SELECT date, currency_pair, rate, scraped_at 
                FROM fx_rates 
                WHERE date >= ? AND currency_pair = 'USD/GHS'
                ORDER BY date DESC
            '''
            
            df = pd.read_sql_query(query, conn, params=(cutoff_date,))
            conn.close()
            
            if not df.empty:
                logger.info(f"Loaded {len(df)} historical records from database")
                # Ensure OHLC columns exist for volatility calculation if they don't in DB
                if 'close' not in df.columns and 'rate' in df.columns:
                    df['open'] = df['rate']
                    df['high'] = df['rate']
                    df['low'] = df['rate']
                    df['close'] = df['rate']
                    df['volume'] = 0
                return df
            
            return None
            
        except Exception as e:
            logger.error(f"Error loading from database: {e}")
            return None
    
    def export_to_json(self, df: pd.DataFrame, volatility_metrics: Dict, output_file: str = "bog_fx_data.json"):
        """Export data and metrics to JSON"""
        try:
            output = {
                'metadata': {
                    'source': 'Bank of Ghana',
                    'currency_pair': 'USD/GHS',
                    'generated_at': datetime.now().isoformat(),
                    'data_points': len(df) if df is not None else 0
                },
                'volatility_metrics': volatility_metrics,
                'rates': df.to_dict('records') if df is not None else []
            }
            
            with open(output_file, 'w') as f:
                json.dump(output, f, indent=2)
            
            logger.info(f"Exported data to {output_file}")
            return output_file
            
        except Exception as e:
            logger.error(f"Error exporting to JSON: {e}")
            return None
    
    def run(self, export_json: bool = True) -> Dict:
        """Main execution method"""
        logger.info("Starting BoG FX Scraper...")
        
        # Scrape historical data (includes current)
        df = self.scrape_historical_rates(days=30)
        
        # Calculate volatility
        if df is not None and not df.empty:
            volatility_metrics = self.calculate_volatility(df)
        else:
            volatility_metrics = {'volatility_30d': None, 'data_points': 0}
        
        # Display results
        print("\n" + "="*60)
        print("BANK OF GHANA - USD/GHS ANALYSIS")
        print("="*60)
        
        if volatility_metrics['volatility_30d']:
            print(f"\n30-Day Volatility: {volatility_metrics['volatility_30d']}%")
            print(f"Mean Rate: {volatility_metrics['mean_rate']}")
            print(f"Range: {volatility_metrics['min_rate']} - {volatility_metrics['max_rate']}")
            print(f"Data Points: {volatility_metrics['data_points']}")
            print(f"Period: {volatility_metrics['date_range']}")
        else:
            print("\nInsufficient data for volatility calculation.")
            print("Run this script daily to build historical data.")
        
        print("\n" + "="*60)
        
        # Export to JSON
        if export_json and df is not None:
            self.export_to_json(df, volatility_metrics)
        
        return {
            'data': df,
            'metrics': volatility_metrics
        }


def main():
    """Main entry point"""
    # Configure logging for standalone execution
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
    )
    
    scraper = BoGFXScraper()
    results = scraper.run()
    
    print("\n✓ Scraping complete!")
    print(f"✓ Database: {scraper.db_path}")
    print(f"✓ JSON export: bog_fx_data.json")
    print("\nTip: Run this script daily to build a 30-day dataset for accurate volatility.")


if __name__ == "__main__":
    main()
