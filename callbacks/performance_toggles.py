"""
callbacks/performance_toggles.py
-------------------------------
Handles toggling the visibility of individual stock lines on the performance chart
when the user clicks on the corresponding KPI card.
"""

from dash import Input, Output, State, ALL, callback, Patch, no_update
import dash

@callback(
    [Output("perf-graph", "figure"),
     Output("perf-bar-chart", "clickData")],
    Input("perf-bar-chart", "clickData"),
    State("perf-graph", "figure"),
    prevent_initial_call=True
)
def toggle_ticker_visibility(click_data, current_fig):
    if not click_data or not current_fig:
        return no_update, no_update

    try:
        point = click_data['points'][0]
        ticker = point.get('y') or point.get('label')
        
        if not ticker or ticker == "Portfolio":
            return no_update, None

        patched_fig = Patch()
        
        found = False
        for i, trace in enumerate(current_fig.get('data', [])):
            if trace.get('name') == ticker:
                # If already hidden, show it; otherwise hide it
                current_vis = trace.get('visible', True)
                is_hidden = current_vis == 'legendonly' or current_vis is False
                patched_fig['data'][i]['visible'] = True if is_hidden else 'legendonly'
                patched_fig['data'][i]['showlegend'] = True if is_hidden else False
                found = True
                break
                
        return (patched_fig if found else no_update), None
    except Exception:
        return no_update, None
