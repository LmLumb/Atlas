"""
scratch/test_bql_port.py
--------------------------
Test BQL service pour recuperer les membres d'un portefeuille Bloomberg AIM.
Dump complet des messages pour debug.
"""
import sys, os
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

# Test 1: BQL service avec syntaxe get/for
print("=== TEST 1: //blp/bqlsvc ===")
if session.openService("//blp/bqlsvc"):
    svc = session.getService("//blp/bqlsvc")
    
    # Plusieurs syntaxes BQL a tester
    queries = [
        f"let(m=Members('{PORTFOLIO_ID}';type=PORT)) get(Name, ID().Weights) for(m)",
        f"Members('{PORTFOLIO_ID}';type=PORT)",
        f"get(Name,ID().Weights) for(Members('{PORTFOLIO_ID}';type=PORT))",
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
                    print(f"  MsgType: {msg.messageType()}")
                    print(f"  {msg}")
            if ev.eventType() == blpapi.Event.RESPONSE:
                break
else:
    print("  //blp/bqlsvc non disponible")

session.stop()
print("\nDone.")
