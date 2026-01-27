from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
import json
import os
from typing import List, Dict
from openbb_ghana.gse_bond_parser_excel import GSEBondParserExcel
from datetime import datetime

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
    return {
        "message": "Ghana Financial Data API for OpenBB",
        "endpoints": ["/fx", "/bonds", "/widgets.json"],
        "status": "active"
    }

@app.get("/widgets.json")
@app.get("/widgets.json/widgets.json")
async def get_widgets():
    """Returns the widgets.json file for OpenBB Workspace integration"""
    if not os.path.exists("widgets.json"):
        raise HTTPException(status_code=404, detail="widgets.json file not found.")
    
    try:
        with open("widgets.json", "r") as f:
            data = json.load(f)
        return data
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error reading widgets.json: {str(e)}")

@app.get("/fx")
async def get_fx():
    """Returns the latest USD/GHS FX rates from Bank of Ghana"""
    if not os.path.exists(FX_DATA_FILE):
        raise HTTPException(status_code=404, detail="FX data file not found. Run the scraper first.")
    
    try:
        with open(FX_DATA_FILE, "r") as f:
            data = json.load(f)
        return data.get("rates", [])
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error reading FX data: {str(e)}")

@app.get("/bonds")
async def get_bonds():
    """Returns the latest GSE Bond yields and volumes"""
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
        
        return standardized_data
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error parsing bond data: {str(e)}")

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
