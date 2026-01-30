from openbb_core.app.router import Router
from openbb_ghana.models import GhanaFXData, GhanaBondData
from typing import List
import json
import os
from openbb_ghana.gse_bond_parser_excel import GSEBondParserExcel

router = Router(prefix="", description="Ghana financial data.")

@router.command()
def fx() -> List[GhanaFXData]:
    """Get the latest USD/GHS FX rates from Bank of Ghana."""
    file_path = "bog_fx_data.json"
    if not os.path.exists(file_path):
        return []
    
    with open(file_path, "r") as f:
        data = json.load(f)
    
    return [GhanaFXData(**r) for r in data.get("rates", [])]

@router.command()
def bonds() -> List[GhanaBondData]:
    """Get the latest GSE Bond yields and volumes."""
    parser = GSEBondParserExcel(headless=True)
    data = parser.run()
    
    results = []
    for tenor, df in data.items():
        records = df.to_dict("records")
        for record in records:
            record["tenor"] = tenor
            results.append(GhanaBondData(**record))
    
    return results
