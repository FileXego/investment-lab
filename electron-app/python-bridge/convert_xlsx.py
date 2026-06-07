"""Convert XLSX file to JSON for Investment Lab Electron app.

Usage:
    python convert_xlsx.py <path-to-xlsx>

Output: JSON object with { name, data } where data is array of row-objects.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

try:
    import openpyxl
except ImportError:
    print(
        json.dumps(
            {
                "error": "openpyxl 未安装。请运行: pip install openpyxl",
                "hint": "openpyxl is required to read .xlsx files",
            }
        ),
        ensure_ascii=False,
    )
    sys.exit(1)


def convert_xlsx(path: str) -> dict:
    """Read an Excel workbook, return { name, data }."""
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    ws = wb.active

    rows = list(ws.iter_rows(values_only=True))
    if not rows:
        return {"name": Path(path).stem, "data": []}

    # First row → headers
    headers = [
        str(h).strip().lower() if h is not None else f"col_{i}"
        for i, h in enumerate(rows[0])
    ]

    data = []
    for row in rows[1:]:
        item = {}
        for i, h in enumerate(headers):
            v = row[i] if i < len(row) else None
            if v is None:
                item[h] = ""
            elif isinstance(v, (int, float)):
                item[h] = float(v)
            else:
                s = str(v).strip()
                # Try to convert numeric strings to numbers
                try:
                    item[h] = float(s) if s else ""
                except ValueError:
                    item[h] = s
        data.append(item)

    wb.close()
    return {"name": Path(path).stem, "data": data}


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print(json.dumps({"error": "用法: convert_xlsx.py <路径>"}))
        sys.exit(1)
    result = convert_xlsx(sys.argv[1])
    print(json.dumps(result, ensure_ascii=False))
