"""
scratch/test_bql_port2.py
--------------------------
Test avec la syntaxe BQL correcte pour l'API (virgule au lieu de point-virgule).
"""
import sys, os, json
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import blpapi

HOST = "localhost"
PORT = 8194
PORTFOLIO_ID = "U31218729-7"

session_options = blpapi.SessionOptions()
session_options.setServerHost(HOST)
session_options.setServerPort(PORT)
session = blpapi.Session(session_options)

if not session.start():
    print("ERREUR: session Bloomberg impossible")
    sys.exit(1)

if not session.openService("//blp/bqlsvc"):
    print("//blp/bqlsvc non disponible")
    session.stop()
    sys.exit(1)

svc = session.getService("//blp/bqlsvc")

# La syntaxe API BQL utilise la VIRGULE (pas le point-virgule)
# et les guillemets pour le type de portefeuille
queries = [
    f"get(Name, ID().Weights) for(Members('{PORTFOLIO_ID}', type=PORT))",
    f"get(Name, ID().Weights) for(Members('{PORTFOLIO_ID}',type=PORT))",
    f"get(Name,ID().Weights) for(Members('{PORTFOLIO_ID}',type='PORT'))",
    f"Members('{PORTFOLIO_ID}',type=PORT)[Name,ID().Weights]",
]

for q in queries:
    print(f"\nQuery: {q}")
    request = svc.createRequest("sendQuery")
    request.set("expression", q)
    session.sendRequest(request)
    
    while True:
        ev = session.nextEvent(3000)
        for msg in ev:
            if msg.messageType() not in ("SessionConnectionUp", "SessionStarted", "ServiceOpened"):
                raw = str(msg)
                try:
                    # Parse the JSON result
                    start = raw.find('"')
                    json_str = raw[raw.find('= "')+3:].strip().strip('"').replace('\\"', '"')
                    data = json.loads(json_str)
                    exceptions = data.get("responseExceptions", [])
                    results = data.get("results", {})
                    if exceptions:
                        print(f"  ERROR: {exceptions[0].get('message', '?')}")
                    elif results:
                        print(f"  SUCCESS! Results keys: {list(results.keys()) if isinstance(results, dict) else type(results)}")
                        print(f"  Full results: {json.dumps(results, indent=2)[:1000]}")
                except Exception as pe:
                    print(f"  Raw: {raw[:500]}")
        if ev.eventType() == blpapi.Event.RESPONSE:
            break

session.stop()
print("\nDone.")
