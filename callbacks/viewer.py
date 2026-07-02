"""
callbacks/viewer.py
-------------------
Handles Database Explorer interactions:
  • Listing tables on page load
  • Displaying any selected table in Ag-Grid
"""

import pandas as pd
from dash import Input, Output, State, callback, html
import dash_ag_grid as dag
from analysis import get_all_tables, get_table_data

@callback(
    Output("db-table-selector", "options"),
    Input("url", "pathname"),
)
def refresh_table_list(pathname):
    if pathname == "/viewer":
        tables = get_all_tables()
        return [{"label": t, "value": t} for t in sorted(tables)]
    return []

@callback(
    Output("viewer-grid-container", "children"),
    [Input("db-table-selector", "value"),
     Input("btn-refresh-viewer", "n_clicks")],
    prevent_initial_call=True
)
def update_table_view(table_name, n):
    if not table_name:
        return html.Div("Please select a table to explore.", className="text-muted p-4")

    data = get_table_data(table_name)
    if not data:
        return html.Div("No data found in this table.", className="text-warning p-4")

    df = pd.DataFrame(data)
    
    # Generate dynamic column definitions based on keys
    col_defs = []
    for col in df.columns:
        col_def = {
            "field": col, 
            "filter": True, 
            "floatingFilter": True,
            "sortable": True, 
            "resizable": True,
            "suppressMenu": False,
            "filterParams": {"buttons": ["reset", "apply"], "closeOnApply": True}
        }
        
        # Determine filter type and formatting based on data type
        if pd.api.types.is_numeric_dtype(df[col]):
            col_def["filter"] = "agNumberColumnFilter"
            if "price" in col.lower() or "weight" in col.lower() or "val" in col.lower():
                col_def["valueFormatter"] = {"function": "d3.format(',.4f')(params.value)"}
            else:
                col_def["valueFormatter"] = {"function": "d3.format(',.0f')(params.value)"}
        elif pd.api.types.is_datetime64_any_dtype(df[col]) or "date" in col.lower():
            col_def["filter"] = "agDateColumnFilter"

        col_defs.append(col_def)

    return dag.AgGrid(
        id="viewer-grid",
        columnDefs=col_defs,
        rowData=data,
        className="ag-theme-balham shadow-sm rounded border",
        style={"height": "850px", "width": "100%"},
        dashGridOptions={
            "pagination": True, 
            "paginationPageSize": 50,
            "enableCellTextSelection": True,
            "ensureDomOrder": True,
            "animateRows": True,
            "defaultColDef": {"flex": 1, "minWidth": 120}
        },
    )
