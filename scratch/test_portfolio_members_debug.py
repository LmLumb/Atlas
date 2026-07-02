"""
scratch/test_portfolio_members_debug.py
----------------------------------------
Version debug : affiche les messages bruts BBG pour diagnostiquer
le format de retour de PORTFOLIO_MEMBERS / PORTFOLIO_MWEIGHT.
"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import blpapi

HOST = "localhost"
PORT = 8194

PORTFOLIO_ID = "U31218729-7"

# Formats a tester pour la security string
SECURITY_CANDIDATES = [
    f"{PORTFOLIO_ID} Client",
    f"{PORTFOLIO_ID}",
    f"U{PORTFOLIO_ID[1:]} Client",   # sans le U
]

session_options = blpapi.SessionOptions()
session_options.setServerHost(HOST)
session_options.setServerPort(PORT)

session = blpapi.Session(session_options)
if not session.start():
    print("ERREUR: Impossible de demarrer la session Bloomberg")
    sys.exit(1)

if not session.openService("//blp/refdata"):
    print("ERREUR: Impossible d'ouvrir //blp/refdata")
    session.stop()
    sys.exit(1)

svc = session.getService("//blp/refdata")

print(f"=== TEST RefData ReferenceDataRequest ===")
print(f"Securities: {SECURITY_CANDIDATES}")
print(f"Fields: PORTFOLIO_MEMBERS, PORTFOLIO_MWEIGHT\n")

request = svc.createRequest("ReferenceDataRequest")
for sec in SECURITY_CANDIDATES:
    request.getElement("securities").appendValue(sec)
for field in ["PORTFOLIO_MEMBERS", "PORTFOLIO_MWEIGHT", "NAME"]:
    request.getElement("fields").appendValue(field)

session.sendRequest(request)

while True:
    ev = session.nextEvent(3000)
    for msg in ev:
        print(f"--- Message type: {msg.messageType()} ---")
        print(msg)  # dump raw message
    if ev.eventType() == blpapi.Event.RESPONSE:
        break

session.stop()
print("\nDone.")
