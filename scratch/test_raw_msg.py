"""
scratch/test_raw_msg.py — dump exact du message BQL pour comprendre la structure
"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import blpapi

HOST, PORT = "localhost", 8194
PORTFOLIO_ID = "U31218729-7"

session_options = blpapi.SessionOptions()
session_options.setServerHost(HOST)
session_options.setServerPort(PORT)
session = blpapi.Session(session_options)
session.start()
session.openService("//blp/bqlsvc")
svc = session.getService("//blp/bqlsvc")
request = svc.createRequest("sendQuery")
request.set("expression", f"get(Name, ID().Weights) for(Members('{PORTFOLIO_ID}', type=PORT))")
session.sendRequest(request)

while True:
    ev = session.nextEvent(5000)
    for msg in ev:
        if msg.messageType() not in ("SessionConnectionUp", "SessionStarted", "ServiceOpened"):
            raw = str(msg)
            print(f"=== messageType: {msg.messageType()} ===")
            print(repr(raw[:300]))  # show raw chars including escape sequences
            print("---")
            # Also try hasElement
            print(f"hasElement('result'): {msg.hasElement('result')}")
            try:
                val = msg.getElement("result")
                print(f"  result element type: {val.datatype()}")
                print(f"  result as string: {repr(val.getValueAsString())[:200]}")
            except Exception as e:
                print(f"  getElement error: {e}")
    if ev.eventType() == blpapi.Event.RESPONSE:
        break

session.stop()
