import blpapi
import pandas as pd
from datetime import datetime

HOST = "localhost"
PORT = 8194

def fetch_bbg_history(tickers, fields, start_date, end_date, periodicity="DAILY"):
    """
    Fetch historical data from Bloomberg.
    periodicity: 'DAILY', 'WEEKLY', 'MONTHLY'
    """
    session_options = blpapi.SessionOptions()
    session_options.setServerHost(HOST)
    session_options.setServerPort(PORT)

    session = blpapi.Session(session_options)
    if not session.start():
        raise RuntimeError("Failed to start Bloomberg session")

    if not session.openService("//blp/refdata"):
        raise RuntimeError("Failed to open //blp/refdata")

    service = session.getService("//blp/refdata")
    request = service.createRequest("HistoricalDataRequest")

    for s in tickers:
        request.getElement("securities").appendValue(s)
    for f in fields:
        request.getElement("fields").appendValue(f)

    # Date format YYYYMMDD
    request.set("startDate", start_date.replace("-", ""))
    request.set("endDate", end_date.replace("-", ""))
    
    # Set Periodicity
    request.set("periodicitySelection", periodicity)

    session.sendRequest(request)

    data = []
    while True:
        ev = session.nextEvent(500)
        for msg in ev:
            if msg.messageType() == "HistoricalDataResponse":
                sec_data = msg.getElement("securityData")
                ticker = sec_data.getElementAsString("security")
                field_data = sec_data.getElement("fieldData")
                
                for i in range(field_data.numValues()):
                    data_point = field_data.getValueAsElement(i)
                    date = data_point.getElementAsString("date")
                    row = {"Ticker": ticker, "Date": date}
                    for f in fields:
                        if data_point.hasElement(f):
                            row[f] = data_point.getElementAsFloat(f)
                    data.append(row)

        if ev.eventType() == blpapi.Event.RESPONSE:
            break

    session.stop()
    return pd.DataFrame(data)


def fetch_portfolio_members(portfolio_id: str) -> pd.DataFrame:
    """
    Fetch portfolio constituents (name, ticker, weight) from Bloomberg via BQL.

    Replicates the Excel formula:
        =@BQL("Members('" & C3 & "';type=PORT)", "Name, ID().Weights", "cols=3;rows=17")

    Note: the API uses commas (not semicolons) as argument separators.
    BQL expression used:
        get(Name, ID().Weights) for(Members('<portfolio_id>', type=PORT))

    Returns a DataFrame with columns: ['Name', 'Ticker', 'Weight (%)']
    """
    import json

    session_options = blpapi.SessionOptions()
    session_options.setServerHost(HOST)
    session_options.setServerPort(PORT)

    session = blpapi.Session(session_options)
    if not session.start():
        raise RuntimeError("Failed to start Bloomberg session")

    if not session.openService("//blp/bqlsvc"):
        session.stop()
        raise RuntimeError("Failed to open //blp/bqlsvc — BQL service not available")

    svc = session.getService("//blp/bqlsvc")
    request = svc.createRequest("sendQuery")

    # API syntax: comma (not semicolon) as argument separator
    bql_expr = f"get(Name, ID().Weights) for(Members('{portfolio_id}', type=PORT))"
    request.set("expression", bql_expr)

    session.sendRequest(request)

    raw_json = None
    while True:
        ev = session.nextEvent(5000)
        for msg in ev:
            if msg.messageType() == "result":
                # BQL message format:
                #   result = "{ \"results\": { ... } }"
                # We extract the JSON string that follows `result = "`
                msg_str = str(msg)
                marker = 'result = "'
                idx = msg_str.find(marker)
                if idx != -1:
                    # Grab everything after the opening quote
                    json_str = msg_str[idx + len(marker):]
                    # Remove the trailing `"` (last character before newline/end)
                    if json_str.endswith('"\n') or json_str.endswith('"'):
                        json_str = json_str.rstrip().rstrip('"')
                    # Unescape the embedded JSON string
                    raw_json = json_str.replace('\\"', '"')
        if ev.eventType() == blpapi.Event.RESPONSE:
            break

    session.stop()

    if not raw_json:
        raise RuntimeError("No BQL response received")

    data = json.loads(raw_json)


    exceptions = data.get("responseExceptions", [])
    if exceptions:
        err_msg = exceptions[0].get("message", "Unknown BQL error")
        raise RuntimeError(f"BQL error: {err_msg}")

    results = data.get("results", {})
    if not results:
        return pd.DataFrame(columns=["Name", "Ticker", "Weight (%)"])

    # Parse Name field: idColumn = tickers, valuesColumn = names
    name_field   = results.get("Name", {})
    weight_field = results.get("ID().Weights", {})

    tickers = name_field.get("idColumn",     {}).get("values", [])
    names   = name_field.get("valuesColumn", {}).get("values", [])
    weights = weight_field.get("valuesColumn", {}).get("values", [])

    # Align to shortest list
    n = min(len(tickers), len(names))
    rows = []
    for i in range(n):
        rows.append({
            "Name":       names[i]   if i < len(names)   else "",
            "Ticker":     tickers[i] if i < len(tickers) else "",
            "Weight (%)": float(weights[i]) if i < len(weights) and weights[i] is not None else 0.0,
        })

    return pd.DataFrame(rows)
