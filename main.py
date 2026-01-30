from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
import json
import os
import logging
from typing import List, Dict
from openbb_ghana.gse_bond_parser_excel import GSEBondParserExcel
from datetime import datetime

# Use uvicorn's logger for FastAPI integration
logger = logging.getLogger("uvicorn.error")

app = FastAPI(title="OpenBB Custom Backend - Ghana Financial Data")

# Enable CORS for OpenBB Workspace
app.add_middleware(
    CORSMiddleware,
    allow_origins=["https://pro.openbb.co", "http://localhost:8000", "http://127.0.0.1:8000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

FX_DATA_FILE = "bog_fx_data.json"

@app.get("/")
async def root():
    logger.info("Root endpoint accessed")
    return {
        "message": "Ghana Financial Data API for OpenBB",
        "endpoints": ["/fx", "/bonds", "/widgets.json"],
        "status": "active"
    }

@app.get("/widgets.json")
async def get_widgets():
    """Returns the widgets.json file for OpenBB Workspace integration"""
    logger.info("Widgets configuration requested")
    if not os.path.exists("widgets.json"):
        logger.error("widgets.json file not found")
        raise HTTPException(status_code=404, detail="widgets.json file not found.")
    
    try:
        with open("widgets.json", "r") as f:
            data = json.load(f)
        logger.debug(f"Returned {len(data)} widget configurations")
        return data
    except Exception as e:
        logger.error(f"Error reading widgets.json: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Error reading widgets.json: {str(e)}")

@app.get("/fx")
async def get_fx():
    """Returns the latest USD/GHS FX rates from Bank of Ghana"""
    logger.info("FX rates requested")
    if not os.path.exists(FX_DATA_FILE):
        logger.error(f"FX data file not found: {FX_DATA_FILE}")
        raise HTTPException(status_code=404, detail="FX data file not found. Run the scraper first.")
    
    try:
        with open(FX_DATA_FILE, "r") as f:
            data = json.load(f)
        rates = data.get("rates", [])
        logger.info(f"Returned {len(rates)} FX rate records")
        return rates
    except Exception as e:
        logger.error(f"Error reading FX data: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Error reading FX data: {str(e)}")

@app.get("/bonds")
async def get_bonds():
    """Returns the latest GSE Bond yields and volumes"""
    logger.info("Bond data requested - starting parser")
    try:
        parser = GSEBondParserExcel(headless=True)
        data = parser.run()
        
        # Standardize the output for OpenBB
        standardized_data = []
        for tenor, df in data.items():
            # Convert DataFrame to list of dicts and add tenor label
            records = df.to_dict("records")
            for record in records:
                record["tenor"] = tenor
                standardized_data.append(record)
        
        logger.info(f"Returned {len(standardized_data)} bond records")
        return standardized_data
    except Exception as e:
        logger.error(f"Error parsing bond data: {str(e)}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Error parsing bond data: {str(e)}")

if __name__ == "__main__":
    import uvicorn
    logger.info("Starting Ghana Financial Data API server...")
    uvicorn.run(
        app, 
        host="127.0.0.1", 
        port=8000,
        log_level="info",
        access_log=True
    )

    # Configure logging for file output
    os.makedirs('logs', exist_ok=True)
    file_handler = logging.FileHandler('logs/ghana_openbb.log')
    file_handler.setFormatter(logging.Formatter('%(asctime)s - %(name)s - %(levelname)s - %(message)s'))
    
    # Add file handler to uvicorn loggers
    logging.getLogger("uvicorn").addHandler(file_handler)
    logging.getLogger("uvicorn.error").addHandler(file_handler)
    logging.getLogger("uvicorn.access").addHandler(file_handler)
    
    